"""Compare two farm_dump.py outputs: exact JSON equality and np.array_equal on every noise array.

    python v87/energyfarm/farm_cmp.py BASE_DIR NEW_DIR      (exit 0 = identical)
"""
import json
import sys
from pathlib import Path

import numpy as np


def main(a, b):
    a, b = Path(a), Path(b)
    ja, jb = json.loads((a / 'farm.json').read_text()), json.loads((b / 'farm.json').read_text())
    bad = []
    for k in sorted(set(ja) | set(jb)):
        if ja.get(k) != jb.get(k):
            diff = [f for f in set(ja.get(k, {})) | set(jb.get(k, {})) if ja.get(k, {}).get(f) != jb.get(k, {}).get(f)]
            bad.append(f'farm {k}: {sorted(diff)}')
    na, nb = np.load(a / 'noise.npz'), np.load(b / 'noise.npz')
    for k in sorted(set(na.files) | set(nb.files)):
        if k not in na.files or k not in nb.files or not np.array_equal(na[k], nb[k]):
            bad.append(f'noise {k}')
    digests = {k: v['digest'][:12] for k, v in ja.items()}
    print(json.dumps(dict(farms=len(ja), arrays=len(na.files), identical=not bad, mismatches=bad, digests=digests)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]))
