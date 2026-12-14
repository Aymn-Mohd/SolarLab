"""Image texture and contrast diagnostics independent of estimator truth."""
import json,cv2,sys,numpy as np
from pathlib import Path
cv2.setNumThreads(1)
def texture(d):
 rows=json.loads((d/'frames.json').read_text())
 out={}
 detector=cv2.ORB_create(1000)
 for cam in ('nav','inspection'):
  seq=[]
  for r in rows[::4]:
   a=cv2.imread(str(d/cam/'rgb'/(r['tag']+'.png')),0)
   seq.append([r['frame'],len(detector.detect(a,None)),float(a.std()),float(np.mean((a>=250)|(a<=4)))])
  z=np.array(seq)
  out[cam]=dict(zip(['entry','turn','exit'],[dict(features=float(np.median(b[:,1])),contrast=float(b[:,2].mean()),clipped=float(b[:,3].mean()),low_texture=float(np.mean(b[:,1]<30))) for b in [z[z[:,0]<=80],z[(z[:,0]>80)&(z[:,0]<552)],z[z[:,0]>=552]]]))
 return out
if __name__=='__main__':
 for name in sys.argv[1:]:
  d=Path(name);result=texture(d)
  print(d,result,flush=True)
  (Path('data/v85')/(d.name+'-texture.json')).write_text(json.dumps(result))
