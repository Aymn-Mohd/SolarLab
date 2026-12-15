"""Compare v8.energy result JSONs between two run directories, ignoring only volatile provenance keys
(created_utc, code digest, runtime_s, command). Exit 0 only if every remaining value is exactly equal.

    python v87/energyfarm/energy_cmp.py BASE_DIR NEW_DIR
"""
import json
import math
import sys
from pathlib import Path

VOLATILE = {'created_utc', 'code', 'runtime_s', 'command'}


def walk(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in set(a) | set(b):
            if path == '' and k in VOLATILE:
                continue
            if k not in a or k not in b:
                out['struct'].append(f'{path}/{k}')
                continue
            walk(a[k], b[k], f'{path}/{k}', out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out['struct'].append(f'{path} len')
            return
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f'{path}[{i}]', out)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if a != b:
            d = abs(a - b)
            out['n'] += 1
            if d > out['max'][0] or (math.isnan(out['max'][0])):
                out['max'] = (d, path)
            if 'wh' in path.lower() or '/total/' in path or '/months/' in path:
                out['wh_max'] = max(out['wh_max'], d)
    elif a != b:
        out['struct'].append(f'{path}: {a!r} != {b!r}'[:200])


def main(base, new):
    base, new = Path(base), Path(new)
    files = sorted(p.name for p in base.glob('*.json') if p.name.startswith(('annual', 'paired')))
    ok = True
    rows = []
    for f in files:
        if not (new / f).exists():
            rows.append(dict(file=f, identical=False, error='missing'))
            ok = False
            continue
        a, b = json.loads((base / f).read_text()), json.loads((new / f).read_text())
        out = dict(n=0, max=(0.0, ''), wh_max=0.0, struct=[])
        walk(a, b, '', out)
        same = out['n'] == 0 and not out['struct']
        ok &= same
        rows.append(dict(file=f, identical=same, numeric_diffs=out['n'], max_abs_diff=out['max'][0],
                         max_at=out['max'][1], max_wh_diff=f"{out['wh_max']:.6f}", struct=out['struct'][:5],
                         runtime_base=a.get('runtime_s'), runtime_new=b.get('runtime_s')))
    print(json.dumps(dict(identical=ok and bool(files), files=rows), indent=1))
    return 0 if ok and files else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
