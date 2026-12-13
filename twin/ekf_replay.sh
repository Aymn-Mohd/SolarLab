set -e
source twin/env.sh
export ROS_DOMAIN_ID=103
"$h/lib/robot_localization/ekf_node" --ros-args -r __node:=ekf_filter_node --params-file twin/config/ekf.yaml &
e=$!
python3 -m twin.trajectory_node "$2" &
t=$!
trap 'kill -INT "$e" "$t" 2>/dev/null || true;wait' EXIT
sleep 1
bin/solarlab replay "$1" --speed 4
sleep .5
python3 - "$2" <<'PY'
from twin.metrics import trajectory
from pathlib import Path
import sys,numpy as np,json
root=Path(sys.argv[1]);load=lambda k:np.loadtxt(root/(k+'.tum'))
gt=load('gt')
result={}
for name in ('wheel','ekf'):
 p=load(name)
 t=np.unique(p[:,0],return_index=True)[1]
 result[name]=trajectory(gt,p[t])
 print(name,result[name])
 assert result[name]['matched']>=.8*len(gt)
(root/'result.json').write_text(json.dumps(result))
PY
