"""Offline per-pose scoring. Compute camera RPE in camera coordinates, including pitch and roll."""
import json,numpy as np
from pathlib import Path
from scipy.spatial.transform import Rotation
root=Path('data/v6/orb')
rows=json.loads((root/'results.json').read_text())
assert len(rows)==480
tilt=np.deg2rad(20)
R=np.array([[1,0,0],[0,-np.sin(tilt),np.cos(tilt)],[0,-np.cos(tilt),-np.sin(tilt)]])
for r in rows:
 file=root/("{profile}-{seed}-{case:02}-{mode}-{repeat}.txt".format(**r))
 t=np.loadtxt(file,ndmin=2)
 gt=np.loadtxt('data/v5/bench/e1a/isaac-{profile}/raw-0/{seed}-{case:03}/groundtruth.txt'.format(**r))
 assert len(t)==len(gt) and np.max(abs(t[:,0]-gt[:,0]))<=.02
 sel=t[:,1]==2;est=t[sel,2:5];truth=gt[sel,1:4]
 r.update(path_m=None,gt_path_m=float(np.linalg.norm(np.diff(gt[:,1:4],axis=0),axis=1).sum()),rpe_per_m=None)
 if r['status']!='ok':continue
 rot=Rotation.from_quat(t[sel,5:9]).as_matrix()
 path=np.r_[0,np.linalg.norm(np.diff(truth,axis=0),axis=1).cumsum()]
 r['path_m']=float(np.linalg.norm(np.diff(est,axis=0),axis=1).sum()*r['scale'])
 err=[]
 for i,j in enumerate(np.searchsorted(path,path+1-1e-7)):
  if j>=len(path):continue
  ref=R.T@(truth[j]-truth[i])
  pred=r['scale']*rot[i].T@(est[j]-est[i])
  err.append(np.linalg.norm(pred-ref)/(path[j]-path[i]))
 r['rpe_per_m']=float(np.sqrt(np.mean(np.square(err)))) if err else None
(root/'camera.json').write_text(json.dumps(rows))
for prof in ['compact','native']:
 for mode in ['mono','rgbd']:
  x=[r for r in rows if r['profile']==prof and r['mode']==mode]
  print(prof,mode,len(x),sum(r['failed'] for r in x),np.mean([r['tracked'] for r in x]))
