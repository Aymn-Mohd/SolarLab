#!/bin/bash
set -eo pipefail
test ! -e runs/usage-hold/PAUSED
ulimit -c 0
d=data/v85/cpu-pilot
mkdir -p "$d"
for k in nav inspection; do
 mkdir -p "$d/$k"
 for f in rgb depth rgb.txt groundtruth.txt;do
  test -e "$d/$k/$f" || ln -s "$PWD/data/v8/turn1/$k/$f" "$d/$k/$f"
 done
done
cp data/v8/turn1/done.json "$d/"
python3 - <<'PY'
import json
rows=json.load(open('data/v8/turn1/frames.json'))
for r in rows:r['smooth']=r['yaw']
json.dump(rows,open('data/v85/cpu-pilot/frames.json','w'))
PY
.local/v8/bin/python -m v85.orb "$d"
