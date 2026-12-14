"""Cell-resolved string I-V with bypass diodes, parallel strings, MPPT and inverter (independent implementation).

Model (documented in README):
* Module parameters: CEC/SAM library entry bundled with pvlib (default LG400N2T-A5, 72 full cells, 3 bypass
  diodes). ``calcparams_cec`` gives module single-diode parameters at the cell irradiance and temperature; they are
  divided into per-cell values (Rs, Rsh, nNsVth / Ns; for the derived ``half144`` topology each half-cell carries
  half the photocurrent and two 72-cell halves are in parallel per substring).
* Each cell uses pvlib ``bishop88`` with reverse breakdown (factor 2e-3, -5.5 V, exponent 3.28, the values pvlib
  documents for PVMismatch). Substrings of 24 cells share a bypass diode, a generic Shockley diode
  (Is = 1e-5 A, n = 1.2, ~0.43 V at 10 A, 25 degC, not a datasheet part).
* Curves are combined on a common current grid (series: add voltages; parallel: add currents on a voltage grid).
* Inverter: CEC/Sandia parameters (default Fronius Primo 10.0-1 240 V) via ``pvlib.inverter.sandia_multi``.

Cell irradiance arrays are (rows, cols) per module: row 0 is the top (high) edge, the last row is the lower edge;
columns 2k and 2k+1 form substring k. ``full72`` uses 12 x 6 cells, ``half144`` uses 24 x 6 half-cells (rows
0-11 upper half, 12-23 lower half).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pvlib

# Reverse breakdown: factor/exponent from PVMismatch (as documented by pvlib); voltage -15 V is a typical c-Si
# value (-10 to -20 V). PVMISMATCH_BREAKDOWN (-5.5 V) is kept as a sensitivity option: with it a single shaded
# cell avalanches before its bypass diode conducts.
BREAKDOWN = dict(breakdown_factor=2e-3, breakdown_voltage=-15.0, breakdown_exp=3.28)
PVMISMATCH_BREAKDOWN = dict(breakdown_factor=2e-3, breakdown_voltage=-5.5, breakdown_exp=3.28)
BYPASS = dict(Is=1e-5, n=1.2, vt=0.025693)
DEFAULT_MODULE = 'LG_Electronics_Inc__LG400N2T_A5'
DEFAULT_INVERTER = 'Fronius_International_GmbH__Fronius_Primo_10_0_1_208_240__240V_'


def _vd_grid(vbr):
    return np.unique(np.r_[np.linspace(0.993 * vbr, -1.0, 140), np.linspace(-1.0, 0.45, 80),
                           np.linspace(0.45, 0.95, 420)])


@dataclass
class Module:
    name: str
    params: dict
    topology: str = 'full72'

    @property
    def shape(self):
        return (12, 6) if self.topology == 'full72' else (24, 6)

    @property
    def pmp_stc(self):
        return float(self.params['I_mp_ref'] * self.params['V_mp_ref'])


def cec_module(name=DEFAULT_MODULE, topology='full72') -> Module:
    db = pvlib.pvsystem.retrieve_sam('CECMod')
    p = {k: (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v) for k, v in db[name].items()}
    if int(p['N_s']) != 72:
        raise ValueError('this layout needs a 72-series-cell module')
    if topology not in ('full72', 'half144'):
        raise ValueError(topology)
    return Module(name, p, topology)


def cec_inverter(name=DEFAULT_INVERTER) -> dict:
    db = pvlib.pvsystem.retrieve_sam('CECInverter')
    return dict(name=name, **{k: (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v)
                              for k, v in db[name].items()})


def bypass_v(i):
    return BYPASS['n'] * BYPASS['vt'] * np.log1p(np.maximum(i, 0) / BYPASS['Is'])


@dataclass
class Curve:
    """Monotone V(I) on the shared current grid; ``bypass`` is a boolean per grid point and substring."""
    v: np.ndarray
    bypass: np.ndarray | None = None
    modules: list | None = None  # per-module V(I), module order (string() only)
    unique: tuple | None = None  # (unique module V(I) curves in np.unique row order, counts) (string() only)


class StringModel:
    """Cell-resolved model of identical modules in series. Thread-free, deterministic, cached per cell state."""

    def __init__(self, module: Module, modules_per_string=12, n_current=1600, imax=None, breakdown=None):
        self.m = module
        self.breakdown = dict(breakdown or BREAKDOWN)
        self.vd = _vd_grid(self.breakdown['breakdown_voltage'])
        self.n = int(modules_per_string)
        p = module.params
        self.imax = float(imax or 1.25 * p['I_sc_ref'] * 1.15)
        self.I = np.linspace(0.0, self.imax, n_current)
        self._cell = {}
        self._sub = {}
        self._vb = -bypass_v(self.I)  # bypass-diode clamp on the current grid (constant per model)

    # -------- cell level
    def cell_v(self, s, tc):
        """Cell V(I) curves for unique irradiance values ``s`` (W/m2) at cell temperature ``tc``. Shape (k, nI)."""
        s = np.maximum(np.atleast_1d(np.asarray(s, float)), 0.1)
        tc = round(float(tc), 2)
        keys = [(round(float(x), 2), round(float(tc), 2)) for x in s]
        todo = sorted({k for k in keys if k not in self._cell})
        if todo:
            ss = np.array([k[0] for k in todo])
            p = self.m.params
            il, io, rs, rsh, nv = pvlib.pvsystem.calcparams_cec(
                ss, tc, p['alpha_sc'], p['a_ref'], p['I_L_ref'], p['I_o_ref'], p['R_sh_ref'], p['R_s'], p['Adjust'])
            ns = 72.0
            if self.m.topology == 'full72':
                il_c, io_c, rs_c, rsh_c = il, io, rs / ns, rsh / ns
            else:
                il_c, io_c, rs_c, rsh_c = il / 2, io / 2, 2 * rs / ns, 2 * rsh / ns
            nv_c = np.broadcast_to(nv / ns, ss.shape)
            vd = self.vd[:, None]
            i, v, _ = pvlib.singlediode.bishop88(vd, il_c, io_c, rs_c, rsh_c, nv_c, **self.breakdown)
            for j, k in enumerate(todo):
                ij, vj = i[:, j], v[:, j]
                if np.any(np.diff(ij) > 1e-9) or np.any(np.diff(vj) < -1e-9):
                    raise RuntimeError('non-monotone cell curve')
                self._cell[k] = np.interp(self.I, ij[::-1], vj[::-1])
        return np.stack([self._cell[k] for k in keys])

    # -------- substring level
    def substring(self, cells, tc):
        """Substring V(I) with bypass. ``cells`` is (24,) for full72 or (2, 24) [upper, lower] for half144."""
        cells = np.asarray(cells, float)
        # Rounding is monotone, so round(sort(x)) == sort(round(x)): the sorted rounded cells are both the cache
        # key and the input to the per-value counts (+ 0.0 folds -0.0 into 0.0 for the byte key).
        if self.m.topology == 'full72':
            parts = [np.round(np.sort(cells.ravel()), 2) + 0.0]
        else:
            parts = [np.round(np.sort(cells[0]), 2) + 0.0, np.round(np.sort(cells[1]), 2) + 0.0]
        key = (self.m.topology[0], *(x.tobytes() for x in parts), round(float(tc), 2))
        hit = self._sub.get(key)
        if hit is not None:
            return hit
        halves = []
        for x in parts:
            u, cnt = np.unique(x, return_counts=True)
            halves.append((self.cell_v(u, tc) * cnt[:, None]).sum(0))
        v = halves[0] if len(halves) == 1 else parallel([halves[0], halves[1]], self.I)
        vb = self._vb
        out = (np.maximum(v, vb), v < vb)
        if len(self._sub) > 200000:
            self._sub.clear()
        self._sub[key] = out
        return out

    def module(self, irr, tc):
        """Module V(I) and bypass state (nI, 3) from a cell irradiance map ``irr`` of shape ``Module.shape``."""
        irr = np.asarray(irr, float)
        if irr.shape != self.m.shape:
            raise ValueError(f'irradiance map must be {self.m.shape}')
        vs, bs = [], []
        for k in range(3):
            blk = irr[:, 2 * k:2 * k + 2]
            cells = blk.ravel() if self.m.topology == 'full72' else np.stack([blk[:12].ravel(), blk[12:].ravel()])
            v, b = self.substring(cells, tc)
            vs.append(v)
            bs.append(b)
        return np.sum(vs, 0), np.stack(bs, 1)

    def string(self, maps, tc):
        """String V(I) and bypass (nI, modules, 3) from per-module maps (modules, rows, cols)."""
        maps = np.asarray(maps, float)
        if maps.shape[0] != self.n:
            raise ValueError('one map per module')
        u, inv, cnt = unique_rows(maps)
        curves = [self.module(x.reshape(self.m.shape), tc) for x in u]
        v = np.zeros_like(self.I)
        for j in np.ravel(inv):
            v += curves[j][0]
        return Curve(v, np.stack([curves[j][1] for j in np.ravel(inv)], 1), modules=[curves[j][0] for j in inv],
                     unique=([c[0] for c in curves], cnt))

    def curve_mpp_sum(self, curve: Curve):
        """``module_mpp_sum`` of the maps a ``string()`` curve was built from, reusing its module curves."""
        return float(sum(c * mpp(self.I, v)['p'] for v, c in zip(*curve.unique)))

    def module_mpp_sum(self, maps, tc):
        """Sum of per-module maxima (module-level MPPT reference: excludes string mismatch)."""
        maps = np.asarray(maps, float)
        u, _, cnt = unique_rows(maps)
        return float(sum(c * mpp(self.I, self.module(x.reshape(self.m.shape), tc)[0])['p'] for x, c in zip(u, cnt)))


def unique_rows(maps):
    """Same result as ``np.unique(np.round(maps, 2).reshape(len(maps), -1), axis=0, return_inverse=True,
    return_counts=True)`` (rows in lexicographic order) without NumPy's structured-dtype row sort, which dominated
    the hourly runtime. Rows are deduplicated by their bytes, then the few unique rows are sorted as tuples."""
    r = np.round(np.asarray(maps, float), 2).reshape(len(maps), -1) + 0.0
    first, rows, inv = {}, [], np.empty(len(r), np.intp)
    for m, row in enumerate(r):
        j = first.setdefault(row.tobytes(), len(rows))
        if j == len(rows):
            rows.append(row)
        inv[m] = j
    order = sorted(range(len(rows)), key=lambda j: tuple(rows[j].tolist()))
    rank = np.empty(len(rows), np.intp)
    rank[order] = np.arange(len(rows))
    inv = rank[inv]
    return np.stack([rows[j] for j in order]), inv, np.bincount(inv, minlength=len(rows))


def parallel(vcurves, I, nv=3000):
    """Combine V(I) curves (same current grid) in parallel: currents add at a common voltage."""
    vmin = min(float(c.min()) for c in vcurves)
    vmax = max(float(c.max()) for c in vcurves)
    V = np.linspace(vmin, vmax, nv)
    tot = np.zeros_like(V)
    for c in vcurves:
        tot += np.interp(V, c[::-1], I[::-1], left=I[-1], right=0.0)
    return np.interp(I, tot[::-1], V[::-1])


def mpp(I, V, window=None):
    """Global maximum power point on a V(I) curve, optionally restricted to a DC voltage window."""
    P = I * V
    ok = np.ones_like(P, bool) if window is None else (V >= window[0]) & (V <= window[1])
    if not ok.any():
        return dict(p=0.0, v=float('nan'), i=0.0, k=-1, in_window=False)
    k = int(np.flatnonzero(ok)[np.argmax(P[ok])])
    p, v, i = float(P[k]), float(V[k]), float(I[k])
    if 0 < k < len(P) - 1 and ok[k - 1] and ok[k + 1]:  # parabolic refinement on P(I)
        y0, y1, y2 = P[k - 1], P[k], P[k + 1]
        den = y0 - 2 * y1 + y2
        if den < 0:
            d = 0.5 * (y0 - y2) / den
            p = float(y1 - 0.25 * (y0 - y2) * d)
            i = float(I[k] + d * (I[1] - I[0]))
            v = p / i if i > 0 else v
    return dict(p=p, v=v, i=i, k=k, in_window=True)


def local_mpp(I, V, start_v, window=None):
    """Hill-climb on P(V) from ``start_v`` to the nearest local maximum (a perturb-and-observe stand-in)."""
    P = I * V
    n = len(V)
    if n > 1 and np.all(V[1:] < V[:-1]):
        order = np.arange(n - 1, -1, -1)  # V(I) strictly decreasing: ascending V is the reversal (== argsort)
    else:
        order = np.argsort(V)  # ties or other order: keep argsort's ordering
    Vs, Ps = V[order], P[order]
    if window is not None:
        keep = (Vs >= window[0]) & (Vs <= window[1])
        Vs, Ps, order = Vs[keep], Ps[keep], order[keep]
        if not len(Vs):
            return dict(p=0.0, v=float('nan'), i=0.0, k=-1, in_window=False)
    m = len(Vs)
    j = int(np.clip(np.searchsorted(Vs, start_v), 0, m - 1))
    while True:
        a, c = j - 1, j + 1
        if a >= 0 and c < m:
            best = c if Ps[c] > Ps[a] else a  # same pick as max([a, c], key=Ps)
        elif a >= 0:
            best = a
        elif c < m:
            best = c
        else:  # one-point window: v0.8.5 raised here (max() of no neighbours); behaviour kept in Phase A
            raise ValueError('max() iterable argument is empty')
        if Ps[best] > Ps[j] + 1e-9:
            j = best
        else:
            break
    k = int(order[j])
    return dict(p=float(P[k]), v=float(V[k]), i=float(I[k]), k=k, in_window=True)


@dataclass
class Inverter:
    """Multi-MPPT inverter. ``model='sandia'`` uses CEC parameters; ``'pvwatts'`` uses explicit pdc0/eta."""
    params: dict = field(default_factory=cec_inverter)
    model: str = 'sandia'
    pdc0: float | None = None
    eta: float = 0.96
    window: tuple | None = None
    mppt_mode: str = 'global'

    def __post_init__(self):
        if self.window is None:
            self.window = (float(self.params.get('Mppt_low', 0)), float(self.params.get('Mppt_high', 1e9)))
        if self.mppt_mode not in ('global', 'local'):
            raise ValueError(self.mppt_mode)

    @property
    def paco(self):
        return float(self.params['Paco']) if self.model == 'sandia' else float(self.pdc0 * self.eta)

    def ac(self, v_dc, p_dc):
        """Return (ac_w, ac_unclipped_w) for per-input DC voltages and powers."""
        v_dc = [max(float(v), 1.0) if np.isfinite(v) else 1.0 for v in v_dc]
        p_dc = [max(float(p), 0.0) for p in p_dc]
        if sum(p_dc) <= 0:
            return 0.0, 0.0
        if self.model == 'sandia':
            # Same arithmetic as pvlib.inverter.sandia_multi (King efficiency summed over inputs, then
            # _sandia_limits), evaluated once: the unclipped value is sandia_multi before its limits.
            q = self.params
            un = _sandia_unclipped(v_dc, p_dc, q)
            ac = q['Paco'] if q['Paco'] < un else un  # np.minimum(Paco, un), NaN propagates
            if sum(p_dc) < q['Pso']:
                ac = -1.0 * abs(q['Pnt'])
            ac = float(ac)
            return max(ac, 0.0), max(un, ac, 0.0)
        pdc = sum(p_dc)
        z = pdc / self.pdc0  # PVWatts v5 part-load curve without the pac0 clip, then clip explicitly
        un = pdc * self.eta / 0.9637 * (-0.0162 * z - 0.0059 / z + 0.9858)
        return min(max(un, 0.0), self.paco), max(un, 0.0)


def _sandia_unclipped(v_dc, p_dc, q):
    """Sandia (King 2007) efficiency for multiple inputs, without the Paco limit (for clipping-loss accounting)."""
    tot = sum(p_dc)
    out = 0.0
    for v, p in zip(v_dc, p_dc):
        dv = v - q['Vdco']
        A = q['Pdco'] * (1 + q['C1'] * dv)
        B = q['Pso'] * (1 + q['C2'] * dv)
        C = q['C0'] * (1 + q['C3'] * dv)
        out += p / tot * ((q['Paco'] / (A - B) - C * (A - B)) * (tot - B) + C * (tot - B) ** 2)
    return float(out)


def operate(I, V, inverter: Inverter, start_v=None, g=None):
    """Operating point chosen by the MPPT: global or local hill-climb, both limited to the MPPT window.
    ``g`` may pass an already computed ``mpp(I, V)``."""
    return dict(global_=mpp(I, V) if g is None else g, op=operating_point(I, V, inverter, start_v))


def operating_point(I, V, inverter: Inverter, start_v=None):
    """The ``op`` of ``operate`` alone (no global MPP; the windowed global search only in global mode)."""
    if inverter.mppt_mode == 'local':
        s = start_v if start_v is not None else 0.8 * float(V.max())
        return local_mpp(I, V, s, inverter.window)
    return mpp(I, V, inverter.window)

