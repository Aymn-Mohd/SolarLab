import cv2,numpy as np,json,sys
from pathlib import Path
d=Path('data/v8')/sys.argv[1]
rows=json.loads((d/'frames.json').read_text())
imgs=[]
for i in [0,200,320,480,640]:
 a=[]
 for cam in ('nav','inspection'):
  p=d/cam
  rgb=cv2.imread(str(p/'rgb'/(rows[i]['tag']+'.png')))
  depth=cv2.imread(str(p/'depth'/(rows[i]['tag']+'.png')),-1)
  assert depth.shape==(240,320) and rgb.shape==(240,320,3)
  cv2.putText(rgb,cam+' '+str(i),(9,22),0,.5,(255,240,150),1,cv2.LINE_AA)
  a.append(rgb)
 imgs.append(np.hstack(a))
cv2.imwrite(str(d/'paired.jpg'),np.vstack(imgs))
