import json,sys,cv2,numpy as np
from pathlib import Path
from v87.storage import read_mask
def mask(path,tag):
    a=read_mask(path/'instance'/tag)
    labels=json.loads((path/'id.json').read_text())
    lookup=np.array([str(labels.get(str(i),f'unknown-{i}')) for i in range(int(a.max())+1)])
    return lookup[a]
d,old=map(Path,sys.argv[1:])
rows=json.loads((d/'frames.json').read_text())
assert len(rows)==4 and rows==json.loads((old/'frames.json').read_text())[:4]
for k in ['nav','inspection']:
 for r in rows:
  tag=r['tag'];f=k+'/rgb/'+tag+'.png'
  mae=np.mean(abs(cv2.imread(str(old/f)).astype(float)-cv2.imread(str(d/f))))
  depth=k+'/depth/'+tag+'.png'
  z=np.mean(cv2.imread(str(old/depth),-1)!=cv2.imread(str(d/depth),-1))
  delta=np.mean(mask(d/k,tag)!=mask(old/k,tag))
  print(k,tag,mae,z,delta)
  assert z==0 and delta==0
