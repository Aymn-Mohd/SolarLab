from pathlib import Path
import sys,numpy as np,json
from twin.examples import Kiss
def solve(pts,mode):
 k=Kiss();k.reset()
 xyz=[]
 for v in pts:
  if mode=='raised':v=v[v[:,2]>-.56]
  if mode=='edges':
   # Remove ground and broad tilted planes, keep vertical structure
   v=v[(v[:,2]>-.55)&(v[:,2]<-.14)]
  if not len(v):return []
  xyz.append(k.predict({'lidar':v})['xyz'])
 return np.array(xyz)
def scans(folder):return [np.fromfile(f,'<f4').reshape(-1,4) for f in sorted((folder/'velodyne').glob('*.bin'))]
if __name__=='__main__':
 path=Path('data/v5/bench/e1b/gazebo/raw-0/100-018')
 pts=scans(path)
 print(len(pts),pts[0].shape,len(set(v.tobytes() for v in pts)),np.percentile(pts[0][:,2],[0,10,50,90,100]))
 for mode in ['all','raised','edges']:
  x=solve(pts,mode)
  if len(x):print(mode,x[-1],np.linalg.norm(np.diff(x,axis=0),axis=1).sum())
def suite():
 from twin.metrics import trajectory
 rows=[]
 dest=Path('data/v6/kiss');dest.mkdir(exist_ok=True,parents=True)
 for n in range(3):
  for folder in sorted(Path(f'data/v5/bench/e1b/gazebo/raw-{n}').glob('10[01]-???')):
   cfg=json.loads((folder/'config.json').read_text())
   pts=scans(folder)
   # Read scan stamps independently of the reference trajectory.
   stamps=np.array([json.loads(r)['sim_ns']/1e9 for r in (folder/'frames.jsonl').read_text().splitlines()])
   k=Kiss();k.reset();est=[];numbers=[]
   for t,v in zip(stamps,pts,strict=True):
    q=v[(v[:,2]>-.55)&(v[:,2]<-.14)]
    numbers.append(len(q))
    if len(q)<6:continue
    p=k.predict({'lidar':q})
    est.append([t,*p['xyz'],0,0,np.sin(p['yaw']/2),np.cos(p['yaw']/2)])
   np.savetxt(dest/f'{n}-{folder.name}.tum',est,fmt='%.9f')
   gt=np.loadtxt(folder/'groundtruth.txt')
   path=lambda a:np.linalg.norm(np.diff(np.array(a)[:,1:4],axis=0),axis=1).sum() if len(a)>1 else 0.
   m=trajectory(gt,est)
   rows.append(dict(seed=cfg['seed'],case=cfg['case'],repeat=n,frames=len(est),min_points=min(numbers),path_m=path(est),gt_m=path(gt),end=est[-1][1:4] if est else None,failed=len(est)<.9*len(gt) or m['status']!='ok' or not .5<path(est)/path(gt)<1.5,**m))
  print(n,len(rows),flush=True)
 for r in rows:
  ref=next(x for x in rows if x['seed']==r['seed'] and x['repeat']==r['repeat'] and x['case']['reference'])
  r['relative_ate']=None if r['failed'] or ref['failed'] or not ref['ate_m'] else r['ate_m']/ref['ate_m']
 (dest/'results.json').write_text(json.dumps(rows))
if __name__=='__main__' and '--suite' in sys.argv:suite()
