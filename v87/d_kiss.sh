set -eu
export PYTHONPATH=$PWD OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
d=$PWD/data/v87/c/$1;mkdir "$d"
for v in v7 v85;do
 test ! -e runs/usage-hold/PAUSED
 src=$PWD/data/$v/lidar/100-flat
 if [[ $v == v7 ]];then src=$PWD/data/v7/lidar/100-10-double-0-flat;fi
 mkdir "$d/$v";ln -s "$src"/{clouds.bin,reference.tum,fast.tum,source.json} "$d/$v/"
 /usr/bin/time -f '%e sec' .local/model5/bin/python "$v/kiss.py" "$d/$v"
 python3 - "$src" "$d/$v" <<'PY'
from pathlib import Path
import sys,json
a,b=[json.loads((Path(d)/'result.json').read_text()) for d in sys.argv[1:]]
for x,y in zip(a,b):
 print(x['method'],x['tracked'],y['tracked'],x['path'],y['path'])
 assert x['method']==y['method'] and x['valid']==y['valid'] and x['tracked']==y['tracked']
PY
done
