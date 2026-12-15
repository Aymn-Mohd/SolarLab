set -eu
exec 9>.local/gpu.lock
flock -n 9 || exit 75
export VPR_RESULTS=$PWD/data/v87/c/$1
mkdir "$VPR_RESULTS"
for m in mix boq netvlad;do
 test ! -e runs/usage-hold/PAUSED
 /usr/bin/time -f 'elapsed %e RSS %M' .local/v6/cuda/bin/python -m v85.retrieval "$m" cuda "${2:---reuse-model}" data/v85/vpr/{100,101}-{plain,service}
done
python3 - <<'PY'
from pathlib import Path
import os,json
files=list(Path(os.environ['VPR_RESULTS']).glob('*/*.json'));assert len(files)==12
for f in files:
 a=json.loads(f.read_text());b=json.loads((Path('data/v85/vpr')/f.parent.name/f.name).read_text())
 assert all(a[k]==b[k] for k in ('rgb','matches','recall_at_1','wrr')),(f,a['recall_at_1'],b['recall_at_1'])
 print(f.parent.name,f.stem,b['seconds'],a['seconds'],a['cuda_bytes'])
PY
