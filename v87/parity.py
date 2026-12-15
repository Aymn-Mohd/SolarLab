from pathlib import Path
import sys,hashlib
from twin.run import chunks
from twin.bridge import readbag
def samples(path):
 for ch in chunks(path):
  seen=False
  for name,m,t,data in readbag(ch/'bag'):
   if name=='/tf_static':
    if seen:continue
    seen=True
   yield name,t,m
  assert seen
root=Path(sys.argv[1])
base=list(samples(root/'stock'))
assert base
for arm in ['compact','loose']:
 path=root/arm
 assert not (path/'latest.json').exists()
 assert bool(list(path.rglob('*.png')))==(arm=='loose')
 assert list(samples(path))==base
print('PASS decoded message and timestamp parity',len(base))
