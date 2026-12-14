"""v0.8.7 Phase A farm equivalence dump (CPU, dev seeds 100-109 only).

    python v87/energyfarm/farm_dump.py OUTDIR

Writes OUTDIR/farm.json (digests, manifests without timings, corridors, routes, index, rejection lists,
tile-cache drive results and full residency-log sha256) and OUTDIR/noise.npz (value_noise / lattice / terrain
height arrays). Compare two dumps with farm_cmp.py.
"""
import copy
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from v8.farm import Farm, TileCache
from v8.farm.cli import drive
from v8.farm.rng import lattice, value_noise
from v8.farm.terrain import Terrain

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / 'v8/farm/configs'


def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def configs():
    out = {}
    for name in ('flat', 'rolling', 'site'):
        out[name] = json.loads((CFG / f'{name}.json').read_text())
    feat = dict(markers=True, combiners=True, inverters=True)
    for seed in range(100, 110):
        out[f'rolling-12x40-s{seed}'] = dict(seed=seed, rows=40, columns=12, pitch=6.0, terrain='rolling', features=feat)
    out['rolling-100x12'] = dict(seed=100, rows=100, columns=12, pitch=6.0, terrain='rolling', features=feat)
    out['flat-100x12'] = dict(seed=100, rows=100, columns=12, pitch=6.0, terrain='flat', features=feat)
    out['twin-30'] = dict(seed=102, rows=30, columns=12, pitch=6.0, terrain='twin',
                          terrain_params=dict(grade=2.0, cross=1.0, rollHeight=0.2, rough=0.02, rut=0.03),
                          jitter=dict(position_m=0.004, yaw_deg=0.1, tilt_deg=0.3), features=feat)
    # full feature set with fence + scatter on rolling terrain; record (not raise) any rejections
    out['rolling-full-record'] = dict(seed=103, rows=100, columns=12, pitch=6.0, terrain='rolling', on_reject='record',
                                      features=dict(markers=True, combiners=True, inverters=True, roads=True, fence=True,
                                                    vegetation_per_100m2=1.0, rocks_per_100m2=0.5))
    # road bowed through the arrays: exercises the road overlap scan and the order of recorded rejections
    out['road-overlap-record'] = dict(seed=104, rows=12, columns=12, pitch=6.0, terrain='rolling', on_reject='record',
                                      features=dict(markers=True, combiners=True, inverters=True, roads=True),
                                      road=dict(curve_m=-9.0, offset_m=-1.0, segment_m=3.0))
    out['road-long-seg-record'] = dict(seed=105, rows=10, columns=8, pitch=6.0, terrain='flat', on_reject='record',
                                       features=dict(markers=True, combiners=True, roads=True),
                                       road=dict(curve_m=-6.0, offset_m=-2.0, segment_m=20.0))
    s = copy.deepcopy(out['site'])
    s['on_reject'] = 'record'
    s['seed'] = 106
    out['site-s106-record'] = s
    return out


def farm_record(name, cfg):
    farm = Farm(cfg)
    m = farm.manifest()
    rec = dict(digest=farm.digest, digest_again=farm.digest, manifest_sha=sha(m), counts=m['counts'],
               rejected=farm.rejected, stats=farm.stats, corridors_sha=sha(farm.corridors),
               route_sha=sha(farm.route()), index_sha=sha(farm.index()), extent=farm._extent,
               catalogue_len=len(farm.catalogue))
    skip = name.startswith('road-') or (name.startswith('rolling-12x40-') and not name.endswith('s100'))
    if not skip:
        cache = TileCache(farm, tile_m=8.0, radius_m=10.0)
        res = drive(farm, cache)
        for k in ('update_ms_median', 'update_ms_p95'):
            res.pop(k)
        rec['drive'] = res
        rec['residency_sha'] = hashlib.sha256(''.join(json.dumps(r) + '\n' for r in cache.log).encode()).hexdigest()
        rec['residency_len'] = len(cache.log)
    return rec


def noise_arrays():
    arr = {}
    rng = np.random.default_rng(np.random.SeedSequence([100, 87]))
    xs = rng.uniform(-300, 300, 20000)
    ys = rng.uniform(-300, 900, 20000)
    for salt in (0, 12345, 2 ** 63 + 17):
        arr[f'vn_{salt}'] = value_noise(salt, xs / 7.3, ys / 9.1)
        arr[f'lat_{salt}'] = lattice(salt, np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64))
    arr['vn_scalar'] = np.array([value_noise(99, float(x), float(y)) for x, y in zip(xs[:300], ys[:300])])
    for mode, params in (('rolling', {}), ('twin', dict(grade=2.0, cross=1.0, rollHeight=0.2, rough=0.02, rut=0.03)),
                         ('rolling', dict(broad_octaves=4, ridge_m=0.2, rollHeight=0.1))):
        t = Terrain(mode, seed=101, **params)
        key = f'h_{mode}_{len(params)}'
        arr[key] = t.height_array(xs, ys)
        arr[key + '_scalar'] = np.array([t.height(float(x), float(y)) for x, y in zip(xs[:300], ys[:300])])
        arr[key + '_grid'] = t.grid(-20, -10, 60, 90, 0.5)[2]
        arr[key + '_tex'] = t.texture(xs, ys)
    return arr


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    recs = {name: farm_record(name, cfg) for name, cfg in configs().items()}
    (out / 'farm.json').write_text(json.dumps(recs, indent=1, sort_keys=True))
    np.savez(out / 'noise.npz', **noise_arrays())
    print('wrote', out, len(recs), 'farms')


if __name__ == '__main__':
    main(sys.argv[1])
