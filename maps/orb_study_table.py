"""Collect runs/orb_study results into one JSON and print the markdown table used in the docs.

  PYTHONPATH=. .local/v8/bin/python maps/orb_study_table.py runs/orb_study
"""
import glob
import json
import sys
from pathlib import Path


def main(root):
    root = Path(root)
    out = {}
    for p in sorted(glob.glob(str(root / 'results/*/orb_segments.json'))):
        out.update(json.load(open(p))['runs'])
    for p in sorted(glob.glob(str(root / '*/orb_public_check.json'))):
        d = json.load(open(p))
        out[Path(p).parent.name] = dict(d['results'], route_length_m=d['done']['route_length_m'])
    (root / 'orb_study_all.json').write_text(json.dumps(out, indent=1))
    f = lambda x, n=3: '—' if x is None else f'{x:.{n}f}'
    print('| run | route (m) | mode | tracked % (LC on / off) | Atlas maps (on / off) | global ATE, LC on (old scoring) | global ATE, LC off | per-map ATE, LC on | per-map ATE, LC off | corridor-segment ATE median / max, LC off |')
    print('|---|---:|---|---:|---:|---:|---:|---:|---:|---|')
    for r, v in out.items():
        for m in ('rgbd', 'mono'):
            a, b = v[m], v[m + '_nolc']
            sa, sb = a['segments'] or {}, b['segments'] or {}
            print(f"| {r} | {v['route_length_m']:.1f} | {m} | {a['tracked_pct']:.1f} / {b['tracked_pct']:.1f} | {a['maps']} / {b['maps']} | "
                  f"{f(a['ate_rmse_m'])} | {f(b['ate_rmse_m'])} | {f(sa.get('per_map_ate_rms_m'))} | {f(sb.get('per_map_ate_rms_m'))} | "
                  f"{f(sb.get('corridor_ate_median_m'))} / {f(sb.get('corridor_ate_max_m'))} |")


if __name__ == '__main__':
    main(sys.argv[1])
