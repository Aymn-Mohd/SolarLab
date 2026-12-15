set -eu
export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1
d=$PWD/data/v87/c/$1;mkdir "$d"
for name in flat physical drive;do
 test ! -e runs/usage-hold/PAUSED
 case "$name" in
 flat) cmd='v8.demo';src=data/v8/stream-100-5-flat;;
 physical) cmd='v8.demo --motion physics';src=data/v8/physical;;
 drive) cmd='v85.sensor_run --motion physics --terrain rolling';src=data/v85/stream-drive-rolling;;
 esac
 .local/v8/bin/python -m $cmd --stream --fast-npz --out "$d/$name"
 python3 - "$src" "$d/$name" <<'PY'
from pathlib import Path
import sys,json
a,b=[json.loads((Path(x)/'complete.json').read_text()) for x in sys.argv[1:]]
assert all(a[k]==b[k] for k in ('checksum','wh','meter_wh','n'))
print('exact',sys.argv[1],b['n'])
PY
done
