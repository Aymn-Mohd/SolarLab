set -eu
export PYTHONPATH=$PWD SOLAR_V7_CAPTURE=$PWD/data/v87/c/$1
mkdir "$SOLAR_V7_CAPTURE"
SL_GUI_CHECK=1 bash v85/gpu.sh "$1-gui" v7/gui.py
test ! -e runs/usage-hold/PAUSED
bash v85/gpu.sh "$1-rtx" v7/render.py compact 100 0 4
python3 - <<'PY'
from pathlib import Path
import os,cv2,numpy as np
d=Path(os.environ['SOLAR_V7_CAPTURE'])/'pilot/compact/100-00'
for k in ['rgb','depth','instance']:
 files=sorted((d/k).glob('*.png'));assert len(files)==4
 for f in files:
  x=cv2.imread(str(f),-1);y=cv2.imread(str(Path('data/v7/dense/compact/100-00')/k/f.name),-1)
  assert x.shape==y.shape
  print(k,f.name,x.shape,np.abs(x.astype(float)-y).mean())
PY
