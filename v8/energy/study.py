"""Paired shade-vs-dust study, annual Kimber replay and a reconciled loss waterfall on one affected string.

Everything here is opt-in and CPU-only. It never edits the Studio engine or v8/pv.py. Ground truth (transmission
maps, case labels) is used only for scoring; policies see only their own synthetic observations.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

from . import electrical as el
from . import weather as wx

VERSION = '0.8.4-dev'
SCHEMA = 'solarlab.v8energy/1'
DEV_SEEDS = range(100, 110)
# Robot costs copied from v8/pv.py (uncalibrated placeholders): 85 W rover, 120 s inspection, 60 s travel,
# 50 Wh per string wash, 90 % charging efficiency.
ROBOT = dict(rover_w=85.0, inspect_s=120.0, travel_s=60.0, clean_wh=50.0, charge_eff=0.9)
STAGES = ['iam', 'temperature', 'shade', 'soiling', 'mismatch', 'mppt', 'inverter', 'clipping']
DUST_CASES = ('uniform_dust', 'edge_deposit', 'substring_patch')


def check_seed(seed):
    if int(seed) not in DEV_SEEDS:
        raise ValueError('dev seeds 100-109 only (0-4 and the MAIN preregistration are sealed)')
    return int(seed)


def rng_for(seed, stream):
    return np.random.default_rng(np.random.SeedSequence([check_seed(seed), int(stream)]))


# ---------------------------------------------------------------- geometry
def rot(yaw_deg, tilt_deg):
    """Same convention as v8/farm/layout.py: tilt about local +X, then yaw about world +Z (ENU)."""
    y, t = math.radians(yaw_deg), math.radians(tilt_deg)
    rz = np.array([[math.cos(y), -math.sin(y), 0], [math.sin(y), math.cos(y), 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
    return rz @ rx


def sun_vector(azimuth_deg, elevation_deg):
    a, e = np.radians(azimuth_deg), np.radians(elevation_deg)
    return np.array([np.cos(e) * np.sin(a), np.cos(e) * np.cos(a), np.sin(e)])


def cell_points(panel, rows, cols):
    """World points (rows, cols, 3) at cell centres on the top face; row 0 = high (+Y local) edge."""
    R = rot(panel.get('yaw_deg', 0), panel.get('tilt_deg', 0))
    w, L, th = panel['size']
    x = ((np.arange(cols) + .5) / cols - .5) * w
    y = (.5 - (np.arange(rows) + .5) / rows) * L
    X, Y = np.meshgrid(x, y)
    loc = np.stack([X, Y, np.full_like(X, th / 2 + 1e-3)], -1)
    return np.asarray(panel['center']) + loc @ R.T


@functools.lru_cache(maxsize=4096)
def _rot_ro(yaw_deg, tilt_deg):
    R = rot(yaw_deg, tilt_deg)
    R.setflags(write=False)
    return R


def beam_blocked(points, boxes, sun, skip=()):
    """Slab test: True where the ray from a point toward the sun hits any oriented box.

    Boxes whose bounding sphere stays outside the tube swept toward the sun by the bounding sphere of all points
    (or lies wholly behind it) are skipped as a whole; every other box gets the unchanged slab test on all points.
    """
    pts = points.reshape(-1, 3)
    hit = np.zeros(len(pts), bool)
    if not len(pts):
        return hit.reshape(points.shape[:-1])
    lo, hi = pts.min(0), pts.max(0)
    pc, pr = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) / 2
    su = sun / float(np.linalg.norm(sun))
    for b in boxes:
        if b.get('id') in skip:
            continue
        c = np.asarray(b['center'], float)
        v = c - pc
        t0 = float(v @ su)
        rr = (pr + float(np.linalg.norm(b['size'])) / 2) * 1.001 + 1e-6  # conservative margin
        if t0 < -rr or float(v @ v) - t0 * t0 > rr * rr:
            continue  # no ray from any point can reach this box
        R = _rot_ro(b.get('yaw_deg', 0), b.get('tilt_deg', 0))
        q = (pts - np.asarray(b['center'])) @ R
        d = sun @ R
        d = np.where(np.abs(d) < 1e-12, 1e-12, d)
        h = np.asarray(b['size']) / 2
        t1, t2 = (-h - q) / d, (h - q) / d
        near = np.minimum(t1, t2).max(1)
        far = np.maximum(t1, t2).min(1)
        hit |= (far > np.maximum(near, 0)) & (far > 1e-6)
    return hit.reshape(points.shape[:-1])


@dataclass
class Site:
    """One affected string in a row with its neighbours and seeded shadow casters (ENU metres)."""
    seed: int
    module: el.Module
    modules: int = 12
    tilt: float = 25.0
    azimuth: float = 180.0
    pitch: float = 6.0
    clearance: float = 0.5
    panels: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    casters: list = field(default_factory=list)
    rover: dict | None = None

    def __post_init__(self):
        check_seed(self.seed)
        if abs(self.azimuth - 180) > 1e-9:
            raise ValueError('study geometry assumes a south-facing row (azimuth 180)')
        w, L = float(self.module.params.get('Width') or 1.0), float(self.module.params.get('Length') or 2.0)
        if not (w == w and L == L):
            w, L = 1.0, 2.0
        zc = self.clearance + L / 2 * math.sin(math.radians(self.tilt))
        gap = 0.02
        self.panels = [dict(id=f'S0-M{j:02}', kind='panel', center=[(j - (self.modules - 1) / 2) * (w + gap), 0.0, zc],
                            size=[w, L, 0.04], yaw_deg=0.0, tilt_deg=self.tilt) for j in range(self.modules)]
        span = self.modules * (w + gap)
        self.rows = [dict(id=f'row{k:+d}', kind='table', center=[0.0, k * self.pitch, zc], size=[span, L, 0.05],
                          yaw_deg=0.0, tilt_deg=self.tilt) for k in (-1, 1)]
        r = rng_for(self.seed, 11)
        self.casters = [
            dict(id='cabinet', kind='inverter_cabinet', center=[float(r.uniform(-.35, .35) * span), -1.9, 0.8],
                 size=[0.8, 0.5, 1.6], yaw_deg=0.0),
            dict(id='pole', kind='camera_pole', center=[float(r.uniform(-.4, .4) * span), -2.6, 2.5],
                 size=[0.15, 0.15, 5.0], yaw_deg=0.0)]
        # Inspection rover: drives along the front edge, stops ROBOT['inspect_s'] in front of each module.
        # PLACEHOLDER geometry (body + camera mast); replace with the integrated rover's dimensions.
        self.rover = dict(id='rover', kind='rover', size=[1.2, 0.9, 0.8], mast=[0.1, 0.1, 1.1], y=-1.6,
                          dwell_s=ROBOT['inspect_s'],
                          x=[p['center'][0] for p in self.panels], start_hour_local=float(r.uniform(7.0, 9.0)))

    def boxes(self, with_casters):
        return self.rows + (self.casters if with_casters else [])

    def rover_boxes(self, t_utc: pd.Timestamp, minutes=1):
        """Rover boxes sampled every ``minutes`` inside the hour starting at ``t_utc`` (synthetic stop-and-go motion,
        travel time between stops neglected). Empty list = rover not beside this string."""
        out = []
        start = self.rover['start_hour_local'] - 4.0  # Asia/Dubai is UTC+4, no DST
        for k in range(60 // minutes):
            h = t_utc.hour + (k + .5) * minutes / 60
            j = int(math.floor((h - start) * 3600 / self.rover['dwell_s'])) if h >= start else -1
            vis = 0 <= j < len(self.rover['x'])
            rv = self.rover
            body = rv['size'][2]
            out.append([dict(id='rover', center=[rv['x'][j], rv['y'], 0.1 + body / 2], size=rv['size']),
                        dict(id='rover_mast', center=[rv['x'][j], rv['y'] + 0.3, 0.1 + body + rv['mast'][2] / 2],
                             size=rv['mast'])] if vis else [])
        return out


# ---------------------------------------------------------------- per-hour irradiance on cells
@dataclass
class Hour:
    t: pd.Timestamp
    beam: float
    diffuse: float
    temp_air: float
    wind: float
    sun_az: float
    sun_el: float
    aoi: float
    iam: float | None = None  # pvlib.iam.physical(aoi), filled once per hour by hours_for


def hours_for(df: pd.DataFrame, meta: dict):
    site = meta['site']
    loc = pvlib.location.Location(site['lat'], site['lon'], 'UTC', site.get('altitude_m', 0))
    sample = pd.DatetimeIndex(df['sample_utc'])
    sp = loc.get_solarposition(sample)
    aoi = pvlib.irradiance.aoi(meta['tilt_deg'], meta['azimuth_deg'], sp['apparent_zenith'], sp['azimuth']).values
    # Column-wise extraction (same element values and dtypes as the former per-row .iloc loop). The IAM is
    # evaluated per hour with the scalar call: pvlib's array path is not bit-identical to it for every angle.
    cols = zip(df.index, df.beam_poa.to_numpy(), (df.sky_poa + df.ground_poa).to_numpy(), df.temp_air.to_numpy(),
               df.wind_speed.to_numpy(), sp['azimuth'].to_numpy(), sp['apparent_elevation'].to_numpy(), aoi)
    return [Hour(t, float(b), float(d), float(ta), float(w), float(az), float(el_), float(a),
                 float(pvlib.iam.physical(float(a))))
            for t, b, d, ta, w, az, el_, a in cols]


class Shade:
    """Beam transmission maps (modules, rows, cols) from geometry. 1 = sunlit, 0 = blocked, fractions = moving."""

    def __init__(self, site: Site):
        self.site = site
        r, c = site.module.shape
        self.pts = np.stack([cell_points(p, r, c) for p in site.panels])
        self.normal = rot(0, site.tilt)[:, 2]

    def beam(self, h: Hour, casters=True, rover=False):
        if h.sun_el <= 0 or h.beam <= 0:
            return np.ones(self.pts.shape[:-1])
        s = sun_vector(h.sun_az, h.sun_el)
        if s @ self.normal <= 0:
            return np.zeros(self.pts.shape[:-1])  # sun behind the module plane: beam is not received
        tb = (~beam_blocked(self.pts, self.site.boxes(casters), s)).astype(float)
        if rover:
            frames = self.site.rover_boxes(h.t)
            acc = np.zeros_like(tb)
            for f in frames:
                acc += beam_blocked(self.pts, f, s) if f else 0
            tb = tb * (1 - acc / len(frames))
        return tb

    def rover_frames(self, h: Hour):
        """Per-minute beam maps while the rover is beside the string (for transient, not hourly, metrics)."""
        if h.sun_el <= 0 or h.beam <= 0:
            return []
        s = sun_vector(h.sun_az, h.sun_el)
        if s @ self.normal <= 0:
            return []
        base = (~beam_blocked(self.pts, self.site.boxes(False), s)).astype(float)
        return [base * (1 - beam_blocked(self.pts, f, s)) for f in self.site.rover_boxes(h.t) if f]


def cell_irradiance(h: Hour, tb, tau, iam=True, beam_factor=1.0):
    """Effective cell irradiance: beam x IAM x geometric beam transmission x dust + diffuse x dust.

    Dust transmission ``tau`` multiplies every component (optical soiling); geometric shade only removes beam
    (diffuse obstruction by casters is not modelled). ``beam_factor`` is the synthetic passing-cloud perturbation.
    """
    m = (h.iam if h.iam is not None else float(pvlib.iam.physical(h.aoi))) if iam else 1.0
    if not np.isfinite(m):
        m = 0.0
    return (h.beam * beam_factor * m * tb + h.diffuse) * tau


def cell_temp(h: Hour, poa_eff):
    p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_polymer']
    return float(pvlib.temperature.sapm_cell(poa_eff, h.temp_air, h.wind, **p))


# ---------------------------------------------------------------- dust maps (optical transmission)
def dust_map(kind, shape, modules, seed, mean=0.9, tau_min=0.4):
    """Transmission maps (modules, rows, cols) with exactly the requested area-mean transmission."""
    r, c = shape
    t = np.ones((modules, r, c))
    if kind in (None, 'clean'):
        return t
    rng = rng_for(seed, 21)
    loss = 1 - mean
    if kind == 'uniform_dust':
        t[:] = mean
    elif kind == 'edge_deposit':
        for m in range(modules):
            n_max = r // 3
            n_min = max(1, math.ceil(loss * r / (1 - tau_min)))
            n = int(rng.integers(n_min, max(n_min, n_max) + 1))
            t[m, r - n:, :] = 1 - loss * r / n
    elif kind == 'substring_patch':
        for m in range(modules):
            k = int(rng.integers(0, 3))
            t[m, :, 2 * k:2 * k + 2] = 1 - 3 * loss
    else:
        raise ValueError(kind)
    if not np.allclose(t.mean((1, 2)), mean, atol=1e-12) or t.min() < 0:
        raise AssertionError('dust map does not match area-mean transmission')
    return t


def edge_from_soiling(s, shape, modules, tau_min=0.4):
    """Kimber soiling fraction ``s`` redistributed to the lower edge with the same area-mean transmission."""
    r, c = shape
    t = np.ones((modules, r, c))
    if s <= 0:
        return t
    n = min(r, max(1, math.ceil(s * r / (1 - tau_min))))
    t[:, r - n:, :] = 1 - s * r / n
    return t


# ---------------------------------------------------------------- plant evaluation and ledger
@dataclass
class Plant:
    module: el.Module
    modules_per_string: int = 12
    clean_strings: int = 2  # clean reference strings on the second MPPT input
    inverter: el.Inverter = field(default_factory=el.Inverter)

    def __post_init__(self):
        self.sm = el.StringModel(self.module, self.modules_per_string)
        self.kwp = self.modules_per_string * (1 + self.clean_strings) * self.module.pmp_stc / 1000
        self._hour = {}
        self._tc = {}

    def prepare(self, hrs):
        """Vectorised SAPM cell temperature for the clean module map of every daylight hour at beam factor 1
        (the per-hour scalar call gives the same values; other beam factors fall back to it)."""
        self._tc = {}
        ones = np.ones((self.modules_per_string,) + self.module.shape)
        day = [h for h in hrs if h.beam + h.diffuse > 0]
        if not day:
            return
        e = np.array([float(cell_irradiance(h, ones, ones, iam=True, beam_factor=1.0).mean()) for h in day])
        p = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_polymer']
        tc = np.asarray(pvlib.temperature.sapm_cell(e, np.array([h.temp_air for h in day]),
                                                    np.array([h.wind for h in day]), **p), float)
        for h, x, t in zip(day, e, tc.tolist()):
            self._tc[(h.t, h.beam, h.diffuse, h.temp_air, h.wind, h.aoi, h.iam, ones.shape)] = (x, t)

    def _invariants(self, h: Hour, shape, beam_factor, tb_ref):
        """Case-independent part of one hour: clean-cell irradiance, cell temperature, p0..p2 and the clean
        reference string operating point. Memoised on the full hour state (the cases of one hour share it)."""
        key = (h.t, h.beam, h.diffuse, h.temp_air, h.wind, h.sun_az, h.sun_el, h.aoi, beam_factor, shape,
               tb_ref.shape, tb_ref.tobytes())
        hit = self._hour.get(key)
        if hit is not None:
            return hit
        sm = self.sm
        ones = np.ones(shape)
        s0 = cell_irradiance(h, ones, ones, iam=False, beam_factor=beam_factor)
        s1 = cell_irradiance(h, ones, ones, iam=True, beam_factor=beam_factor)
        e = float(s1.mean())
        pre = self._tc.get((h.t, h.beam, h.diffuse, h.temp_air, h.wind, h.aoi, h.iam, shape))
        tc = pre[1] if pre is not None and pre[0] == e else cell_temp(h, e)
        p0 = sm.module_mpp_sum(s0, 25.0)
        p1 = sm.module_mpp_sum(s1, 25.0)
        p2 = sm.module_mpp_sum(s1, tc)
        ref = sm.string(cell_irradiance(h, tb_ref, np.ones_like(tb_ref), iam=True, beam_factor=beam_factor), tc)
        rop = el.operating_point(sm.I, ref.v, self.inverter)
        if len(self._hour) >= 1024:
            self._hour.clear()
        out = self._hour[key] = (tc, p0, p1, p2, rop)
        return out

    def dc(self, h: Hour, tb, tau, beam_factor=1.0, tb_clean=None):
        """``evaluate(...)['dc']`` in detailed mode without the rest of the ledger (same string and MPPT)."""
        ones = np.ones_like(tb)
        tc = self._invariants(h, ones.shape, beam_factor, ones if tb_clean is None else tb_clean)[0]
        cur = self.sm.string(cell_irradiance(h, tb, tau, iam=True, beam_factor=beam_factor), tc)
        return el.operating_point(self.sm.I, cur.v, self.inverter)['p']

    def evaluate(self, h: Hour, tb, tau, beam_factor=1.0, tb_clean=None, mode='detailed', sr=None,
                 order_check=False):
        """Hourly ledger for the affected string (string 0). Returns dict of W values for this hour.

        ``mode='detailed'``: cell transmission maps ``tau`` (no SR multiplier allowed).
        ``mode='legacy_sr'``: clean cell maps, string DC multiplied by row soiling ratio ``sr`` (no cell map).
        Using both raises: soiling must enter exactly once.
        """
        sm = self.sm
        ones = np.ones_like(tb)
        if mode == 'detailed':
            if sr is not None:
                raise ValueError('detailed mode uses cell transmission; legacy SR multiplier would double count')
        elif mode == 'legacy_sr':
            if sr is None or not np.all(tau == 1):
                raise ValueError('legacy_sr needs sr and clean transmission maps (soiling enters once)')
        else:
            raise ValueError(mode)
        tb_ref = ones if tb_clean is None else tb_clean
        tc, p0, p1, p2, rop = self._invariants(h, ones.shape, beam_factor, tb_ref)
        s3 = cell_irradiance(h, tb, ones, iam=True, beam_factor=beam_factor)
        s4 = cell_irradiance(h, tb, tau, iam=True, beam_factor=beam_factor)
        p3 = sm.module_mpp_sum(s3, tc)
        cur = sm.string(s4, tc)
        p4 = sm.curve_mpp_sum(cur)  # == sm.module_mpp_sum(s4, tc), same module curves
        g = el.mpp(sm.I, cur.v)
        op = el.operating_point(sm.I, cur.v, self.inverter)
        p5, p6 = g['p'], op['p']
        if mode == 'legacy_sr':
            p4 = p3 * sr
            p5, p6 = g['p'] * sr, op['p'] * sr
        # clean reference strings on MPPT 2 (row shading and temperature as the control, no casters, no dust):
        # rop comes from _invariants
        pin = [max(p6, 0.0), max(rop['p'], 0.0) * self.clean_strings]
        vin = [op['v'], rop['v']]
        ac, ac_un = self.inverter.ac(vin, pin)
        share = pin[0] / sum(pin) if sum(pin) > 0 else 0.0
        out = dict(p0=p0, iam=p0 - p1, temperature=p1 - p2, shade=p2 - p3, soiling=p3 - p4, mismatch=p4 - p5,
                   mppt=p5 - p6, inverter=p6 - ac_un * share, clipping=(ac_un - ac) * share, ac=ac * share,
                   dc=p6, dc_global=g['p'], v_op=op['v'], i_op=op['i'], tc=tc, plant_ac=ac, plant_dc=sum(pin),
                   clipped=bool(ac_un - ac > 1e-6), in_window=bool(op['in_window']))
        if mode == 'detailed' and op['k'] >= 0:
            b = cur.bypass[op['k']]
            out['bypass'] = [[int(m), int(s)] for m, s in zip(*np.nonzero(b))]
            mv = np.array([v[op['k']] for v in cur.modules])  # == sm.module(x, tc)[0][k] for x in s4
            out['module_w'] = (mv * op['i']).round(2).tolist()
        else:
            out['bypass'], out['module_w'] = [], []
        out['shaded_cells'] = int((tb < 1).sum()) if h.beam > 0 else 0
        if order_check:  # soiling first, then shade: shows how much the two overlap
            s3b = cell_irradiance(h, ones, tau, iam=True, beam_factor=beam_factor)
            p3b = sm.module_mpp_sum(s3b, tc)
            out['alt_order'] = dict(soiling=p2 - p3b, shade=p3b - p4)
        total = sum(out[k] for k in STAGES) + out['ac']
        if abs(total - p0) > 1e-6 * max(1.0, p0):
            raise AssertionError(f'waterfall does not close: {total} vs {p0}')
        return out


ZERO = dict(p0=0.0, **{k: 0.0 for k in STAGES}, ac=0.0, dc=0.0, dc_global=0.0, v_op=float('nan'), i_op=0.0,
            tc=float('nan'), plant_ac=0.0, plant_dc=0.0, clipped=False, in_window=True, bypass=[], module_w=[],
            shaded_cells=0)


# ---------------------------------------------------------------- paired day study
CASES = {
    'clean': dict(kind='control', label='Clean control (row geometry only)'),
    'passing_cloud': dict(kind='cloud', label='Synthetic passing cloud: beam x0.25 for 2 h (perturbation of all-sky data)'),
    'structural_shadow': dict(kind='shade', label='Cabinet and camera pole shadows (geometric, beam only)'),
    'moving_rover': dict(kind='shade', label='Inspection rover stopping 120 s at each module (1-min sampled, beam only)'),
    'uniform_dust': dict(kind='dust', label='Uniform dust, area-mean optical transmission 0.90'),
    'edge_deposit': dict(kind='dust', label='Lower-edge deposit, area-mean optical transmission 0.90'),
    'substring_patch': dict(kind='dust', label='Patch confined to one substring per module, area-mean 0.90'),
    'blind_shadow': dict(kind='shade', label='Blinded soft shadow tuned to match uniform-dust DC at the reference hour'),
}


def pick_days(df, month=3, horizon=7):
    """Deterministic reference day: clearest day (max daily POA) in ``month`` that leaves ``horizon`` days after
    and has no daytime_missing/filled rows."""
    daily = df.poa_global.resample('D').sum()
    if 'qa' in df:
        bad = df.qa.str.contains('daytime_missing|filled_synthetic').resample('D').max().astype(bool)
        daily = daily[~bad.reindex(daily.index, fill_value=False)]
    cand = daily[(daily.index.month == month)]
    cand = cand[cand.index + pd.Timedelta(days=horizon) <= daily.index[-1]]
    return cand.idxmax().normalize()


def run_paired(df, meta, seed=100, day=None, horizon=7, plant: Plant | None = None, export_maps=True):
    """Paired shade/dust/cloud cases on one string with matched weather, then wash replay and three policies."""
    seed = check_seed(seed)
    wx.assert_no_second_cloud(meta, None)
    module = plant.module if plant else el.cec_module()
    plant = plant or Plant(module)
    site = Site(seed, module, tilt=meta['tilt_deg'], azimuth=meta['azimuth_deg'])
    shade = Shade(site)
    day = pd.Timestamp(day, tz='UTC') if day is not None else pick_days(df, horizon=horizon)
    sel = df[(df.index >= day) & (df.index < day + pd.Timedelta(days=horizon + 1))]
    hrs = hours_for(sel, meta)
    plant.prepare(hrs)
    day0 = [h for h in hrs if h.t < day + pd.Timedelta(days=1)]
    ref = max(day0, key=lambda h: h.beam + h.diffuse)  # reference hour: peak POA on day 0
    rng_cloud = rng_for(seed, 31)
    cloud_start = ref.t + pd.Timedelta(hours=int(rng_cloud.integers(-2, 1)))
    shape, M = module.shape, plant.modules_per_string
    taus = {k: dust_map(k if k in DUST_CASES else None, shape, M, seed) for k in CASES}
    # blinded soft shadow: beam transmission x on the lower half of every module, x solved at the reference hour
    tb_ref_rows = shade.beam(ref, casters=False)
    target = plant.evaluate(ref, tb_ref_rows, taus['uniform_dust'])['dc']
    lo, hi = 0.0, 1.0
    half = np.zeros((M,) + shape, bool)
    half[:, shape[0] // 2:, :] = True
    for _ in range(40):
        x = (lo + hi) / 2
        dcx = plant.dc(ref, np.where(half, x * tb_ref_rows, tb_ref_rows), taus['clean'])  # 40 exact steps
        lo, hi = (x, hi) if dcx < target else (lo, x)
    blind_x = (lo + hi) / 2

    rows_only = {}

    def row_beam(h):  # row-only beam transmission, computed once per hour (read-only downstream)
        if h.t not in rows_only:
            rows_only[h.t] = shade.beam(h, casters=False)
        return rows_only[h.t]

    def tb_for(case, h):
        if case == 'structural_shadow':
            return shade.beam(h, casters=True)
        if case == 'moving_rover':
            return shade.beam(h, casters=False, rover=True)
        base = row_beam(h)
        if case == 'blind_shadow':
            return np.where(half, blind_x * base, base)
        return base

    def bf_for(case, h):
        if case == 'passing_cloud' and cloud_start <= h.t < cloud_start + pd.Timedelta(hours=2):
            return 0.25
        return 1.0

    def run(case, h, washed=False):
        if h.beam + h.diffuse <= 0:
            return dict(ZERO)
        tau = taus['clean'] if (washed and case in DUST_CASES) else taus[case]
        bf = bf_for(case, h) if h.t < day + pd.Timedelta(days=1) else 1.0  # cloud only on day 0
        return plant.evaluate(h, tb_for(case, h), tau, bf, tb_clean=row_beam(h), order_check=(h is ref))

    cases = {}
    for case, info in CASES.items():
        rows0 = [run(case, h) for h in hrs]
        # washing only changes the dust map, so non-dust cases are unchanged by it (copies, not re-evaluations)
        rows1 = [run(case, h, washed=True) for h in hrs] if case in DUST_CASES else [dict(r) for r in rows0]
        cases[case] = dict(info=info, before=rows0, after=rows1)
    clean0 = np.array([r['dc'] for r, h in zip(cases['clean']['before'], hrs) if h in day0])
    # ---- summaries
    out_cases = {}
    for case, c in cases.items():
        d0 = [r for r, h in zip(c['before'], hrs) if h in day0]
        later = [k for k, h in enumerate(hrs) if h not in day0]
        dc0 = np.array([r['dc'] for r in d0])
        tb_ref = tb_for(case, ref)
        beam_w = ref.beam / (ref.beam + ref.diffuse)
        eff_t = (beam_w * tb_ref * bf_for(case, ref) + (1 - beam_w)) * taus[case]
        recov = sum(c['after'][k]['ac'] - c['before'][k]['ac'] for k in later) / 1000
        if case not in DUST_CASES and abs(recov) > 1e-9:
            raise AssertionError(f'{case}: washing changed energy without removable soil')
        wf = {k: round(sum(r[k] for r in d0), 3) for k in ['p0', *STAGES, 'ac']}
        refrow = next(r for r, h in zip(c['before'], hrs) if h is ref)
        oc = {
            'label': c['info']['label'], 'kind': c['info']['kind'],
            'dust_transmission_area_mean': round(float(taus[case].mean()), 6),
            'effective_transmission_ref_hour': round(float(eff_t.mean()), 6),
            'electrical_ratio_day0': round(float(dc0.sum() / clean0.sum()), 6),
            'electrical_ratio_ref_hour': round(refrow['dc'] / next(r for r, h in zip(cases['clean']['before'], hrs) if h is ref)['dc'], 6),
            'dc_wh_day0': round(float(dc0.sum()), 2), 'ac_wh_day0': round(sum(r['ac'] for r in d0), 2),
            'bypass_hours_day0': int(sum(1 for r in d0 if r['bypass'])),
            'shade_hours_day0': int(sum(1 for r in d0 if r['shaded_cells'])),
            'wash_recovery_kwh_horizon': round(recov, 5), 'waterfall_day0_wh': wf,
            'ref_hour': dict(utc=ref.t.isoformat(), dc_w=round(refrow['dc'], 2), v_op=round(refrow['v_op'], 2),
                             i_op=round(refrow['i_op'], 3), bypass=refrow['bypass'], module_w=refrow['module_w'],
                             alt_order=refrow.get('alt_order')),
            'hourly': dict(utc=[h.t.isoformat() for h in day0], dc_w=[round(r['dc'], 2) for r in d0],
                           ac_w=[round(r['ac'], 2) for r in d0], v_op=[None if not np.isfinite(r['v_op']) else round(r['v_op'], 1) for r in d0],
                           bypass_substrings=[len(r['bypass']) for r in d0], shaded_cells=[r['shaded_cells'] for r in d0],
                           clipped=[r['clipped'] for r in d0]),
        }
        day_h = [(h, r) for h, r in zip(day0, d0) if h.sun_el > 10]
        if day_h:
            lh, lr = min(day_h, key=lambda x: x[0].sun_el)
            cr = next(r for r, h in zip(cases['clean']['before'], hrs) if h is lh)
            oc['low_sun_hour'] = dict(utc=lh.t.isoformat(), sun_el=round(lh.sun_el, 2),
                                      electrical_ratio=round(lr['dc'] / cr['dc'], 6) if cr['dc'] > 0 else None,
                                      bypass=lr['bypass'])
        if case == 'moving_rover':
            worst = None
            for h in day0:
                if h.beam + h.diffuse <= 0:
                    continue
                frames = shade.rover_frames(h)
                if not frames:
                    continue
                cdc = plant.evaluate(h, shade.beam(h, casters=False), taus['clean'])['dc']
                for tbf in frames:
                    r = plant.evaluate(h, tbf, taus['clean'])
                    ratio = r['dc'] / cdc if cdc > 0 else 1.0
                    if worst is None or ratio < worst['ratio']:
                        worst = dict(utc_hour=h.t.isoformat(), sun_el=round(h.sun_el, 2), ratio=round(ratio, 6),
                                     shaded_cells=int((tbf < 1).sum()), bypass=r['bypass'])
            oc['transient_worst_minute'] = worst or dict(note='rover shadow never reached the string on day 0')
        if export_maps:
            oc['maps_ref_hour'] = dict(beam_transmission=np.round(tb_ref, 4).tolist(),
                                       dust_transmission=np.round(taus[case], 4).tolist())
        out_cases[case] = oc
    pol = policies(seed, cases, hrs, day0, ref, taus, out_cases, tb_for)
    return dict(schema=SCHEMA, version=VERSION, kind='paired_day', seed=seed, created_utc=_now(),
                code=code_digest(), weather=weather_summary(meta), plant=plant_summary(plant),
                geometry=dict(panels=site.panels, rows=site.rows, casters=site.casters, rover=site.rover,
                              cell_grid=dict(shape=list(shape), row0='top (high) edge', substring='columns 2k,2k+1')),
                reference=dict(day_utc=day.isoformat(), horizon_days=horizon, ref_hour_utc=ref.t.isoformat(),
                               sun_az=round(ref.sun_az, 2), sun_el=round(ref.sun_el, 2),
                               cloud_window_utc=[cloud_start.isoformat(), (cloud_start + pd.Timedelta(hours=2)).isoformat()],
                               blind_shadow_beam_transmission=round(blind_x, 6),
                               blind_target_dc_w=round(target, 3)),
                cases=out_cases, policies=pol, notes=NOTES)


def decide(mode, **obs):
    """Only normalized synthetic observations cross this interface."""
    fields = {'power': {'power_ratio'}, 'image': {'image_ratio'},
              'fusion': {'power_ratio', 'ochre_fraction'}}
    if mode not in fields or set(obs) != fields[mode] or not all(np.isfinite(list(obs.values()))):
        raise ValueError('unexpected policy inputs')
    if mode == 'fusion':
        ratio = obs['power_ratio'] if obs['ochre_fraction'] > .03 else 1.
    else:
        ratio = obs[mode + '_ratio']
    estimate = float(min(1., max(0., ratio)))
    return estimate, estimate < .95


def policies(seed, cases, hrs, day0, ref, taus, summary, tb_for):
    """Power-only, image-only and fused cleaning decisions from synthetic observations (truth only for scoring)."""
    rng = rng_for(seed, 41)
    gain = 1 + rng.normal(0, 0.003)  # common meter calibration error
    insp = min(day0, key=lambda h: abs(((h.t.hour + 4) % 24) - (9 + int(rng.integers(0, 3)))))
    rows = []
    clean_dc = [r['dc'] for r, h in zip(cases['clean']['before'], hrs) if h in day0]
    for case, c in cases.items():
        d0 = [(r, h) for r, h in zip(c['before'], hrs) if h in day0]
        good = [k for k, (r, h) in enumerate(d0) if h.beam + h.diffuse >= 400 and clean_dc[k] > 0]
        meas = np.array([d0[k][0]['dc'] * gain * (1 + rng.normal(0, 0.004)) for k in good])
        pred = np.array([clean_dc[k] for k in good])  # calibrated clean-DC prediction (weather + model, no truth)
        sr_power = float(np.median(meas / pred)) if len(good) else 1.0
        tb = tb_for(case, insp)
        tau = taus[case]
        dust_cover = float((1 - tau).mean()) + rng.normal(0, 0.005)  # ochre deposit area x opacity seen by camera
        dark = float((tb < 0.5).mean()) * (insp.beam / max(insp.beam + insp.diffuse, 1e-9))
        color_cue = max(0.0, dust_cover)  # dust is colour-distinct; shadows are not
        sr_image = 1 - (max(0.0, dust_cover) + dark + rng.normal(0, 0.005))
        truth = summary[case]['electrical_ratio_day0']
        later = [k for k, h in enumerate(hrs) if h not in day0]
        for mode in ('power', 'image', 'fusion'):
            inputs = {'power': dict(power_ratio=sr_power), 'image': dict(image_ratio=sr_image),
                      'fusion': dict(power_ratio=sr_power, ochre_fraction=color_cue)}
            est, act = decide(mode, **inputs[mode])
            dust = case in DUST_CASES
            gross = sum((c['after'][k]['ac'] if act else c['before'][k]['ac']) - c['before'][k]['ac'] for k in later) / 1000
            inspect_wh = 0.0 if mode == 'power' else ROBOT['rover_w'] * ROBOT['inspect_s'] / 3600
            travel_s = ROBOT['travel_s'] if act else 0.0
            work_wh = inspect_wh + (ROBOT['rover_w'] * travel_s / 3600 + ROBOT['clean_wh'] if act else 0.0)
            charge = work_wh / ROBOT['charge_eff']
            rows.append(dict(seed=seed, case=case, mode=mode, estimate=round(est, 5), truth_ratio=truth,
                             clean=bool(act), unnecessary=int(act and not dust), missed=int(dust and not act),
                             inspection_wh=round(inspect_wh, 4), travel_s=travel_s, charge_wh=round(charge, 4),
                             recovered_kwh=round(gross, 5), net_kwh=round(gross - charge / 1000, 5),
                             row_sr_error_pp=round(100 * abs(est - truth), 4)))
    return rows


# ---------------------------------------------------------------- annual replay
def run_annual(df, meta, seed=100, plant: Plant | None = None, wash_every_days=None, cases=None,
               kimber=dict(cleaning_threshold=6.0, soiling_loss_rate=0.0015, grace_period=14, max_soiling=0.3)):
    """Hourly replay with Kimber soiling from the separate rainfall column. Monthly reconciled waterfall per case.

    Cases: ``legacy_sr`` (clean cells x row SR), ``uniform`` and ``edge`` (cell transmission, same area-mean),
    ``shadow`` (structural casters, no dust), ``shadow_uniform`` (both; reports shade-first vs soiling-first split). Robot charging is booked for scheduled washes.
    """
    seed = check_seed(seed)
    wx.assert_no_second_cloud(meta, None)
    module = plant.module if plant else el.cec_module()
    plant = plant or Plant(module)
    site = Site(seed, module, tilt=meta['tilt_deg'], azimuth=meta['azimuth_deg'])
    shade = Shade(site)
    rain = df['rain_mm'].astype(float)
    washes = None
    if wash_every_days:
        days = pd.date_range(df.index[0].normalize() + pd.Timedelta(days=wash_every_days), df.index[-1],
                             freq=f'{int(wash_every_days)}D', tz='UTC')
        washes = days + pd.Timedelta(hours=20)  # 00:00 local wash
    soil = _kimber(rain, washes, kimber)
    hrs = hours_for(df, meta)
    plant.prepare(hrs)
    shape, M = module.shape, plant.modules_per_string
    ones = np.ones((M,) + shape)
    cases = cases or ['legacy_sr', 'uniform', 'edge', 'shadow', 'shadow_uniform']
    rec = {c: [] for c in cases}
    for k, h in enumerate(hrs):
        s = float(soil.iloc[k])
        if h.beam + h.diffuse <= 0:
            for c in cases:
                rec[c].append(dict(ZERO))
            continue
        base = shade.beam(h, casters=False)
        cast = shade.beam(h, casters=True) if {'shadow', 'shadow_uniform'} & set(cases) else None
        for c in cases:
            if c == 'legacy_sr':
                r = plant.evaluate(h, base, ones, mode='legacy_sr', sr=1 - s, tb_clean=base)
            elif c == 'uniform':
                r = plant.evaluate(h, base, np.full_like(ones, 1 - s), tb_clean=base)
            elif c == 'edge':
                r = plant.evaluate(h, base, edge_from_soiling(s, shape, M), tb_clean=base)
            elif c == 'shadow':
                r = plant.evaluate(h, cast, ones, tb_clean=base)
            elif c == 'shadow_uniform':
                r = plant.evaluate(h, cast, np.full_like(ones, 1 - s), tb_clean=base,
                                   order_check=True)
            else:
                raise ValueError(c)
            rec[c].append(r)
    idx = df.index
    poa = df.poa_global.values
    robot = pd.Series(0.0, index=idx)
    if washes is not None:
        wh = (ROBOT['rover_w'] * ROBOT['travel_s'] / 3600 + ROBOT['clean_wh']) / ROBOT['charge_eff']
        for w in washes:
            if w in robot.index:
                robot[w] += wh
    out = {}
    for c in cases:
        f = pd.DataFrame([{k: r[k] for k in ['p0', *STAGES, 'ac', 'dc', 'clipped']} | dict(
            bypass=bool(r['bypass']), shaded=bool(r['shaded_cells'])) for r in rec[c]], index=idx)
        f['poa'] = poa
        f['robot'] = robot.values if c != 'shadow' else 0.0
        months = {}
        for m, g in f.groupby(f.index.strftime('%Y-%m')):
            row = {k: round(float(g[k].sum()), 3) for k in ['p0', *STAGES, 'ac', 'dc']}
            gap = row['p0'] - sum(row[k] for k in STAGES) - row['ac']
            if abs(gap) > 1e-3 * max(1.0, row['p0']) + 1e-3:
                raise AssertionError(f'monthly waterfall gap {gap}')
            row.update(poa_kwh_m2=round(float(g.poa.sum() / 1000), 3), clip_hours=int(g.clipped.sum()),
                       bypass_hours=int(g.bypass.sum()), shade_hours=int(g.shaded.sum()),
                       robot_wh=round(float(g.robot.sum()), 3))
            row['net_wh'] = round(row['ac'] - row['robot_wh'], 3)
            kwp = plant.modules_per_string * module.pmp_stc / 1000
            row['yield_kwh_kwp'] = round(row['ac'] / 1000 / kwp, 4)
            row['pr'] = round(row['yield_kwh_kwp'] / row['poa_kwh_m2'], 4) if row['poa_kwh_m2'] else None
            months[m] = row
        tot = {k: round(sum(v[k] for v in months.values()), 3) for k in ['p0', *STAGES, 'ac', 'dc', 'robot_wh', 'net_wh', 'poa_kwh_m2', 'clip_hours', 'bypass_hours', 'shade_hours']}
        tot['yield_kwh_kwp'] = round(tot['ac'] / 1000 / (plant.modules_per_string * module.pmp_stc / 1000), 3)
        tot['pr'] = round(tot['yield_kwh_kwp'] / tot['poa_kwh_m2'], 4)
        out[c] = dict(months=months, total=tot)
        alt = [r.get('alt_order') for r in rec[c] if r.get('alt_order')]
        if alt:
            out[c]['order_sensitivity_wh'] = dict(
                shade_first=dict(shade=round(tot['shade'], 3), soiling=round(tot['soiling'], 3)),
                soiling_first=dict(shade=round(sum(a['shade'] for a in alt), 3),
                                   soiling=round(sum(a['soiling'] for a in alt), 3)))
    return dict(schema=SCHEMA, version=VERSION, kind='annual', seed=seed, created_utc=_now(), code=code_digest(),
                weather=weather_summary(meta), plant=plant_summary(plant), kimber=kimber,
                wash_every_days=wash_every_days, soiling=dict(mean=round(float(soil.mean()), 5),
                                                              max=round(float(soil.max()), 5)),
                cases=out, stage_order=['p0 (STC-linear cells, 25 degC, no IAM)', *STAGES, 'ac'], notes=NOTES)


def _kimber(rain, washes, kimber):
    wd = None if washes is None else pd.DatetimeIndex(washes)
    s = pvlib.soiling.kimber(rain, manual_wash_dates=wd, **kimber)
    return s.fillna(0.0)


# ---------------------------------------------------------------- export helpers
NOTES = [
    'Optional v0.8.4 PV extension. Never replaces the Studio fast reference or v8/pv.py outputs.',
    'Weather is all-sky PVGIS; no extra cloud loss is applied. passing_cloud is a labelled synthetic perturbation.',
    'Soiling enters once: either cell transmission (detailed) or the legacy SR multiplier, never both.',
    'Geometric shade removes beam only; diffuse obstruction by casters and rows is not modelled.',
    'Bypass-diode state is electrical only; no temperature or fire-risk inference is made from it.',
    'Robot costs are uncalibrated placeholders copied from v8/pv.py.',
    'Image observations are synthetic feature models, not renders; RGB darkness is never treated as irradiance.',
]


def code_digest():
    h = hashlib.sha256()
    files = sorted(Path(__file__).parent.glob('*.py'))
    for f in files:
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return dict(sha256=h.hexdigest(), files=[f.name for f in files], pvlib=pvlib.__version__,
                numpy=np.__version__, pandas=pd.__version__)


def weather_summary(meta):
    return {k: meta.get(k) for k in ('source', 'type', 'database', 'years', 'horizon', 'tilt_deg', 'azimuth_deg',
                                     'pvgis_aspect_deg', 'sky', 'convention', 'units', 'csv_sha256', 'path')} | dict(
        rain=(meta.get('rain') or {}).get('source'), licence=meta.get('licence'),
        rain_licence=(meta.get('rain') or {}).get('licence'))


def plant_summary(plant: Plant):
    p = plant.module.params
    inv = plant.inverter
    return dict(module=plant.module.name, topology=plant.module.topology, source='CEC module library via pvlib/SAM',
                pmp_stc_w=round(plant.module.pmp_stc, 2), modules_per_string=plant.modules_per_string,
                string_kwp=round(plant.modules_per_string * plant.module.pmp_stc / 1000, 3),
                clean_strings_mppt2=plant.clean_strings, plant_kwp=round(plant.kwp, 3),
                inverter=inv.params.get('name'), inverter_model=inv.model, paco_w=inv.paco,
                mppt_window_v=list(inv.window), mppt_mode=inv.mppt_mode,
                dc_ac_ratio=round(plant.kwp * 1000 / inv.paco, 3),
                cell_breakdown=plant.sm.breakdown, bypass_diode=el.BYPASS,
                stc=dict(isc=p['I_sc_ref'], voc=p['V_oc_ref'], imp=p['I_mp_ref'], vmp=p['V_mp_ref']))


def _now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def export_json(result, path):
    """Write a result dict as strict JSON (no NaN). Returns the path and its sha256."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def clean(x):
        if isinstance(x, float) and not math.isfinite(x):
            return None
        if isinstance(x, dict):
            return {str(k): clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        if isinstance(x, (np.floating,)):
            return clean(float(x))
        if isinstance(x, (np.integer,)):
            return int(x)
        if isinstance(x, np.bool_):
            return bool(x)
        return x
    text = json.dumps(clean(result), indent=1, allow_nan=False)
    tmp = path.with_name(path.name + '.part')
    tmp.write_text(text)
    tmp.replace(path)
    return str(path), hashlib.sha256(text.encode()).hexdigest()
