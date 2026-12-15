"""beam_blocked (pruned, cached rotations) vs the v0.8.5 implementation: array_equal on study and farm geometry."""
import math
import time
import numpy as np
from v8.energy import study as st, electrical as el
from v8.farm import Farm


def old(points, boxes, sun, skip=()):
    pts = points.reshape(-1, 3)
    hit = np.zeros(len(pts), bool)
    for b in boxes:
        if b.get('id') in skip:
            continue
        R = st.rot(b.get('yaw_deg', 0), b.get('tilt_deg', 0))
        q = (pts - np.asarray(b['center'])) @ R
        d = sun @ R
        d = np.where(np.abs(d) < 1e-12, 1e-12, d)
        h = np.asarray(b['size']) / 2
        t1, t2 = (-h - q) / d, (h - q) / d
        near = np.minimum(t1, t2).max(1)
        far = np.maximum(t1, t2).min(1)
        hit |= (far > np.maximum(near, 0)) & (far > 1e-6)
    return hit.reshape(points.shape[:-1])


rng = np.random.default_rng(107)
suns = [st.sun_vector(az, el_) for az, el_ in zip(rng.uniform(0, 360, 400), rng.uniform(0.5, 89.5, 400))]
suns += [st.sun_vector(180, e) for e in (7, 51.2442, 30, 89.9)] + [np.array([0., 0., 1.]), np.array([0., -1e-13, 1.])]
bad = tested = 0
tot_old = tot_new = 0.0
mod = el.cec_module()
for seed in (100, 101, 102):
    site = st.Site(seed, mod)
    sh = st.Shade(site)
    t = st.Hour(None, 0, 0, 0, 0, 0, 0, 0)
    sets = [site.boxes(True), site.boxes(False)]
    for f in site.rover_boxes(__import__('pandas').Timestamp('2023-03-10 05:00', tz='UTC')):
        if f:
            sets.append(f)
    farm = Farm(dict(seed=seed, rows=5, columns=12, pitch=6.0, terrain='rolling',
                     features=dict(markers=True, combiners=True, inverters=True)))
    panels = [p for p in farm.panels() if p['row'] == 1 and p['column'] < 12]
    skip = {p['id'] for p in panels}
    cast = [o for o in farm.catalogue if o['id'] not in skip]
    for p in farm.catalogue:
        for foot in p.get('supports', []):
            cast.append(dict(center=[*foot['xy'], foot['ground_z'] + foot['length'] / 2], size=[.07, .07, foot['length']]))
    fpts = np.stack([st.cell_points(p, 12, 6) for p in panels])
    for s in suns:
        for boxes, pts in [(b, sh.pts) for b in sets] + [(cast, fpts), (farm.catalogue, fpts)]:
            sk = skip if boxes is farm.catalogue else ()
            t0 = time.perf_counter(); a = old(pts, boxes, s, sk); t1 = time.perf_counter()
            b = st.beam_blocked(pts, boxes, s, sk); t2 = time.perf_counter()
            if boxes is cast:
                tot_old += t1 - t0; tot_new += t2 - t1
            tested += 1
            bad += not np.array_equal(a, b)
print(f'beam_blocked mismatches {bad} of {tested}; farm casters ({len(cast)} boxes) old {1e3*tot_old/len(suns)/3:.2f} ms new {1e3*tot_new/len(suns)/3:.2f} ms per call')
raise SystemExit(1 if bad else 0)
