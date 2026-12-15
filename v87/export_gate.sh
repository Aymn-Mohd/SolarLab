set -e
source twin/env.sh
d=$PWD/data/v87/c/$1;mkdir "$d"
for arm in stock compact;do
 test ! -e runs/usage-hold/PAUSED
 flags=()
 if [[ $arm == compact ]];then flags+=(--compact-recording --large-mcap --no-cdr-hashes);fi
 /usr/bin/time -f '%e s' python3 -m v8.export data/v8/stream-100-5-flat "$d/$arm" "${flags[@]}"
 du -sb "$d/$arm"
 bin/solarlab audit --data "$d/$arm"
 bin/solarlab replay "$d/$arm" --speed 100 --fast-discovery
done
python3 - "$d" <<'PY'
from twin.bridge import readbag
from pathlib import Path
import sys,itertools
d=Path(sys.argv[1])
def items(arm):
 count=0
 for k,m,t,_ in readbag(d/arm/'bag'):
  if k=='/tf_static':
   count+=1
   if count>1:continue
  yield k,m,t
 assert count==(120 if arm=='stock' else 1)
for i,(a,b) in enumerate(itertools.zip_longest(items('stock'),items('compact')),1):assert a==b
assert not list((d/'compact').rglob('*.png'))
print('PASS parity',i)
PY
