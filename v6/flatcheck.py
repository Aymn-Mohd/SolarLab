"""Compare legacy/dev flat sensor and plant outputs from a shared unmodified input."""
import json,sys
from pathlib import Path
def raw(path):
 for f in sorted(Path(path).glob('chunk-*/frames.jsonl')):
  for line in f.read_text().splitlines():
   v=json.loads(line);yield {k:v[k] for k in ['frame','sim_ns','observations','gt','sun','sr','cloud','ac_w','wh']}
a=list(raw('data/v6/paired-1-after/twin'))
b=list(raw('data/v6/flat-control'))
assert a==b and len(a)==361
print('Exact flat record parity',len(a))
