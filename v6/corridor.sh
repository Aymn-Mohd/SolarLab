set -e
ulimit -c 0
exec 9>.local/gpu.lock
flock 9
df -h .
export LD_LIBRARY_PATH=$PWD/.local/v6/prefix/lib:$LD_LIBRARY_PATH
d=$PWD/data/v6/corridor
mkdir -p "$d/rgb" "$d/depth"
python3 - <<'PY'
import json
from pathlib import Path
p=Path('data/v5/rtx/native/100-00/snapshot.json')
s=json.loads(p.read_text())
s['poses']=[[8+.02*i,3.,0.,0,25+i/20] for i in range(201)]
Path('data/v6/corridor/snapshot.json').write_text(json.dumps(s))
PY
if ! test -f "$d/render.json";then
 nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 >"$d/gpu.csv" &
 pid=$!
 trap 'kill "$pid" 2>/dev/null || true' EXIT
 /usr/bin/time -v -o "$d/gpu.time" "$HOME/isaac-sim/isaac-sim-standalone-5.1.0-linux-x86_64/python.sh" -u "$PWD/v6/render.py" "$d" e1a
 kill "$pid";trap - EXIT
fi
flock -u 9
python3 - <<'PY'
from pathlib import Path
import cv2,numpy as np,json
d=Path('data/v6/corridor')
with (d/'rgb.txt').open('w') as f,(d/'groundtruth.txt').open('w') as g:
 for i,(x,y,_,_,sec) in enumerate(json.loads((d/'snapshot.json').read_text())['poses']):
  tag=f'{1802678400+sec:.9f}'
  a=np.load(d/f'{i:04}.depth.npy');h,w=a.shape;v,u=np.ogrid[:h,:w]
  z=a/np.sqrt(1+((v+.5-h/2)**2+(u+.5-w/2)**2)/(w/2)**2)
  assert cv2.imwrite(str(d/'depth'/(tag+'.png')),np.where((z>0)&(z<13),5000*z,0).astype('u2'))
  print(tag,f'{i:04}.png',file=f);print(tag,x,y,0,0,0,0,1,file=g)
PY
sed 's/Camera.fps: 1$/Camera.fps: 20/' data/v6/orb/native.yaml > "$d/camera.yaml"
for mode in mono rgbd;do
 for rep in 1 2 3 4 5;do
  .local/v6/orb/track .local/v6/orb/Vocabulary/ORBvoc.txt "$d/camera.yaml" "$mode" "$d" "$d/$mode-$rep.txt" >"$d/$mode-$rep.log" 2>&1
  awk '$2==2{n++}END{print FILENAME,n+0,NR}' "$d/$mode-$rep.txt"
 done
done
