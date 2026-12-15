"""local_mpp (reversal) vs the v0.8.5 implementation on model string curves: exact dict equality + timing."""
import math
import time
import numpy as np
from v8.energy import electrical as el


def old(I, V, start_v, window=None):
    P = I * V
    order = np.argsort(V)
    Vs, Ps = V[order], P[order]
    if window is not None:
        keep = (Vs >= window[0]) & (Vs <= window[1])
        Vs, Ps, order = Vs[keep], Ps[keep], order[keep]
        if not len(Vs):
            return dict(p=0.0, v=float('nan'), i=0.0, k=-1, in_window=False)
    j = int(np.clip(np.searchsorted(Vs, start_v), 0, len(Vs) - 1))
    while True:
        nb = [x for x in (j - 1, j + 1) if 0 <= x < len(Vs)]
        best = max(nb, key=lambda x: Ps[x])
        if Ps[best] > Ps[j] + 1e-9:
            j = best
        else:
            break
    k = int(order[j])
    return dict(p=float(P[k]), v=float(V[k]), i=float(I[k]), k=k, in_window=True)


def same(a, b):
    return a.keys() == b.keys() and all(a[k] == b[k] or (isinstance(a[k], float) and math.isnan(a[k]) and math.isnan(b[k])) for k in a)


rng = np.random.default_rng(108)
inv = el.Inverter()
curves = []
for topo in ('full72', 'half144'):
    sm = el.StringModel(el.cec_module(topology=topo))
    shp = sm.m.shape
    for t in range(60):
        maps = np.full((12,) + shp, rng.uniform(100, 1000))
        k = rng.integers(0, 12, rng.integers(0, 6))
        maps[k] *= rng.uniform(0, 1, (len(k),) + shp) ** 2
        curves.append((sm.I, sm.string(maps, rng.uniform(20, 70)).v))
I0 = curves[0][0]
curves.append((I0, np.r_[np.linspace(500, 300, 800), np.full(800, 300.0)]))  # ties -> argsort fallback
bad = n = 0
ta = tb = 0.0
for I, V in curves:
    for _ in range(40):
        sv = rng.uniform(-50, 1.1 * V.max())
        for w in (None, inv.window, (V.min() + 1, V.min() + 2), (2e3, 3e3)):
            try:
                t0 = time.perf_counter(); a = old(I, V, sv, w); t1 = time.perf_counter()
            except ValueError as e:
                a = ('ValueError', str(e)); t1 = time.perf_counter()
            try:
                b = el.local_mpp(I, V, sv, w); t2 = time.perf_counter()
            except ValueError as e:
                b = ('ValueError', str(e)); t2 = time.perf_counter()
            ta += t1 - t0; tb += t2 - t1
            n += 1
            bad += not (a == b if isinstance(a, tuple) or isinstance(b, tuple) else same(a, b))
print(f'local_mpp mismatches {bad} of {n}; old {1e6*ta/n:.1f} us new {1e6*tb/n:.1f} us per call')
raise SystemExit(1 if bad else 0)
