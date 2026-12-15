import numpy as np,json
from pathlib import Path
from scipy.spatial.transform import Rotation
from twin.metrics import trajectory
d=Path('data/v6/corridor')
gt=np.loadtxt(d/'groundtruth.txt')
results=[]
for mode in ['mono','rgbd']:
 for rep in range(1,6):
  raw=np.loadtxt(d/f'{mode}-{rep}.txt')
  assert len(raw)==len(gt) and np.max(abs(raw[:,0]-gt[:,0]))<=.02
  sel=raw[:,1]==2
  est=raw[sel][:,[0,2,3,4,5,6,7,8]]
  x=gt[sel]
  m=trajectory(gt,est,mode=='mono')
  rot=Rotation.from_quat(est[:,4:]).as_matrix()
  err=[]
  for i in range(len(est)-50):
   j=i+50
   delta=rot[i].T@(est[j,1:4]-est[i,1:4])*m['scale']
   err.append(np.linalg.norm(delta-(x[j,1:4]-x[i,1:4])))
  m['rpe_per_m']=float(np.sqrt(np.mean(np.square(err))))
  m.update(mode=mode,rep=rep,tracked=float(sel.mean()),failed=bool(sel.mean()<.9),path_m=float(np.linalg.norm(np.diff(est[:,1:4],axis=0),axis=1).sum()*m['scale']),forward_m=float((est[-1,1]-est[0,1])*m['scale']))
  results.append(m)
 print(mode,{k:round(np.mean([r[k] for r in results[-5:]]),5) for k in ['tracked','ate_m','path_m','forward_m','rpe_per_m']})
(d/'scores.json').write_text(json.dumps(results))
