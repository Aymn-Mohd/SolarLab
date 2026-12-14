"""CPU-only generator and residency benchmark.

    python3 -m v8.farm.cli generate --config v8/farm/configs/rolling.json --out data/v8/farm/rolling-100
    python3 -m v8.farm.cli bench --out data/v8/farm/bench-<tag>
"""
import argparse
import json
import math
import os
import resource
import subprocess
import time
from pathlib import Path
import numpy as np
from . import Farm, TileCache, VERSION

ROOT = Path(__file__).resolve().parents[2]


def revision():
    try:
        rev = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(['git', 'status', '--porcelain', '--', 'v8/farm'], cwd=ROOT, capture_output=True,
                               text=True).stdout.strip()
        return dict(git=rev, v8_farm_uncommitted=bool(dirty))
    except OSError:
        return dict(git=None)


def drive(farm, cache, speed=0.4, step_m=0.5, check=True):
    """Drive the serpentine route at constant speed; return per-update timings and equivalence."""
    route = farm.route()
    times, mismatches, positions = [], 0, 0
    for (ax, ay), (bx, by) in zip(route, route[1:]):
        length = math.hypot(bx - ax, by - ay)
        n = max(1, int(math.ceil(length / step_m)))
        vx, vy = (bx - ax) / length * speed, (by - ay) / length * speed
        for k in range(n):
            x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            t = time.perf_counter()
            cache.update(x, y, vx, vy)
            times.append(time.perf_counter() - t)
            positions += 1
            if check and cache.visible(x, y) != cache.reference(x, y):
                mismatches += 1
    return dict(updates=positions, mismatches=mismatches, invariant=cache.check(), misses=len(cache.misses),
                update_ms_median=round(1e3 * float(np.median(times)), 4),
                update_ms_p95=round(1e3 * float(np.percentile(times, 95)), 4),
                peak_objects=cache.totals['peak_objects'], peak_tiles=cache.totals['peak_tiles'],
                total_loads=cache.totals['loaded'], total_unloads=cache.totals['unloaded'])


def generate(config, out, tile_m=8.0, radius_m=10.0):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    t = time.perf_counter()
    farm = Farm(config)
    gen_s = time.perf_counter() - t
    cat = farm.to_json(indent=None, separators=(',', ':'))
    (out / 'catalogue.json').write_text(cat)
    (out / 'corridors.json').write_text(json.dumps(farm.corridors, indent=1))
    (out / 'route.json').write_text(json.dumps(farm.route()))
    (out / 'index.json').write_text(json.dumps(farm.index()))
    x0, y0, x1, y1 = farm._extent
    xs, ys, zs = farm.terrain.grid(x0, y0, x1, y1, 1.0)
    np.savez_compressed(out / 'heightfield_1m.npz', x=xs, y=ys, z=zs.astype('<f4'))
    cache = TileCache(farm, tile_m=tile_m, radius_m=radius_m, log_limit=None)  # residency.jsonl keeps every update
    res = drive(farm, cache)
    with (out / 'residency.jsonl').open('w') as f:
        for r in cache.log:
            f.write(json.dumps(r) + '\n')
    m = farm.manifest()
    m.update(revision=revision(), generate_s=round(gen_s, 4), catalogue_bytes=len(cat),
             tile_cache=dict(tile_m=tile_m, radius_m=radius_m, pad_m=round(cache.pad, 4), **res),
             maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    (out / 'manifest.json').write_text(json.dumps(m, indent=1, sort_keys=True))
    return m


def bench(out, seed=100):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for terrain in ('flat', 'rolling'):
        for n in (5, 40, 100):
            cfg = dict(seed=seed, rows=n, columns=12, pitch=6.0, terrain=terrain,
                       features=dict(markers=True, combiners=True, inverters=True))
            m = generate(cfg, out / f'{terrain}-{n:03}')
            r = dict(terrain=terrain, rows=n, objects=sum(m['counts'].values()), generate_s=m['generate_s'],
                     catalogue_bytes=m['catalogue_bytes'], **{k: m['tile_cache'][k] for k in (
                         'updates', 'mismatches', 'invariant', 'misses', 'update_ms_median', 'update_ms_p95',
                         'peak_objects', 'peak_tiles', 'total_loads', 'total_unloads')}, maxrss_mb=m['maxrss_mb'])
            rows.append(r)
            print(json.dumps(r), flush=True)
    (out / 'bench.json').write_text(json.dumps(dict(generator=VERSION, revision=revision(), host=os.uname().nodename,
                                                    note='CPU-only residency bookkeeping; no rendering, no GPU',
                                                    rows=rows), indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('generate')
    g.add_argument('--config', required=True)
    g.add_argument('--out', required=True)
    g.add_argument('--tile-m', type=float, default=8.0)
    g.add_argument('--radius-m', type=float, default=10.0)
    b = sub.add_parser('bench')
    b.add_argument('--out', required=True)
    b.add_argument('--seed', type=int, default=100)
    a = ap.parse_args()
    if a.cmd == 'generate':
        m = generate(json.loads(Path(a.config).read_text()), a.out, a.tile_m, a.radius_m)
        print(json.dumps({k: m[k] for k in ('seed', 'counts', 'catalogue_sha256', 'generate_s', 'tile_cache')}))
    else:
        bench(a.out, a.seed)


if __name__ == '__main__':
    main()
