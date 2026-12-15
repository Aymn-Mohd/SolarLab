"""Farm build / digest / tile-drive timings (single thread, best of N).

    python v87/energyfarm/farm_time.py OUT.json [repeats]
"""
import json
import sys
import time
from pathlib import Path

from v8.farm import Farm, TileCache
from v8.farm.cli import drive

ROOT = Path(__file__).resolve().parents[2]
FEAT = dict(markers=True, combiners=True, inverters=True)
CASES = {
    'rolling-100x12': dict(seed=100, rows=100, columns=12, pitch=6.0, terrain='rolling', features=FEAT),
    'flat-100x12': dict(seed=100, rows=100, columns=12, pitch=6.0, terrain='flat', features=FEAT),
    'rolling-100x12-full': dict(seed=103, rows=100, columns=12, pitch=6.0, terrain='rolling', on_reject='record',
                                features=dict(FEAT, roads=True, fence=True, vegetation_per_100m2=1.0,
                                              rocks_per_100m2=0.5)),
    'site': json.loads((ROOT / 'v8/farm/configs/site.json').read_text()),
}


def best(fn, n):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = fn()
        ts.append(time.perf_counter() - t)
    return min(ts), r


def main(out, n=5):
    n = int(n)
    res = {}
    for name, cfg in CASES.items():
        build, farm = best(lambda: Farm(cfg), n)
        dig, _ = best(lambda: [farm.digest for _ in range(10)], n)
        row = dict(build_s=round(build, 4), digest_x10_s=round(dig, 5))
        if name == 'rolling-100x12':
            d, _ = best(lambda: drive(farm, TileCache(farm, tile_m=8.0, radius_m=10.0), check=False), 3)
            row['drive_s'] = round(d, 4)
        res[name] = row
        print(name, row, flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == '__main__':
    main(*sys.argv[1:])
