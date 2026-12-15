from pathlib import Path
from v8.poses import T,Rot,rpe
from twin.metrics import trajectory
import os,subprocess,json,numpy as np,sys,itertools

def score(extended):
    root=Path(sys.argv[1]);up=Path('.local/v6/orb').resolve()
    assert (root/'done.json').is_file()
    rows=json.loads((root/'frames.json').read_text())
    os.environ['LD_LIBRARY_PATH']=str(up.parent/'prefix/lib')+':'+os.getenv('LD_LIBRARY_PATH','')
    def transform(a):
     return T(Rot.from_quat(a[4:]).as_matrix(),a[1:4])
    scores=[]
    for view,mode in ([('nav','rgbd')] if '--forward-rgbd' in sys.argv else itertools.product(['nav','inspection'],['mono','rgbd'])):
     if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
     seq=root/view;dst=seq/mode;dst.mkdir(exist_ok=True)
     if (dst/'score.json').exists():scores.append(json.loads((dst/'score.json').read_text()));continue
     (dst/'camera.yaml').write_text(Path('data/v6/orb/compact.yaml').read_text().replace('Camera.fps: 1\n','Camera.fps: 20\n'))
     # Explicit estimator input tree excludes masks, annotations and evaluator poses.
     obs=seq/'observations';obs.mkdir(exist_ok=True)
     for n in ('rgb','depth','rgb.txt'):
      if not (obs/n).exists():(obs/n).symlink_to('../'+n)
     assert sorted(x.name for x in obs.iterdir())==['depth','rgb','rgb.txt']
     with (dst/'tracker.log').open('w') as f:
      from v87.orb_runner import run
      rc=run(up,mode,obs,dst,f,180)
     log=(dst/'tracker.log').read_text(errors='replace')
     gt=np.loadtxt(seq/'groundtruth.txt')
     path=dst/'pred.txt'
     e=np.loadtxt(path,ndmin=2) if path.exists() and path.stat().st_size else np.empty((0,9))
     ok=np.zeros(len(gt),bool);ok[:len(e)]=e[:,1]==2
     assert np.allclose(gt[:len(e),0],e[:,0],atol=.02,rtol=0)
     head=np.array([r['headland'] for r in rows])
     maps=log.count('Creation of new map with id');resets=log.count('Active map reset recieved')
     valid=ok.mean()>=.9 and len(e)==len(gt) and rc==0 and maps==1 and not resets
     est=e[e[:,1]==2][:,[0,2,3,4,5,6,7,8]]
     m=trajectory(gt[ok],est,mode=='mono')
     scale=m.get('scale',1)
     ratio=float(scale*np.linalg.norm(np.diff(est[:,1:4],axis=0),axis=1).sum()/np.linalg.norm(np.diff(gt[:,1:4],axis=0),axis=1).sum())
     valid=bool(valid and m['status']=='ok' and .5<=ratio<=1.5)
     spans=[list(g) for value,g in itertools.groupby(range(len(gt)),key=lambda i:ok[i]) if value]
     errors=[]
     if valid:
      for ids in spans:
       if len(ids)<2:continue
       G=np.array([transform(gt[i]) for i in ids]);E=np.array([transform(e[i,[0,2,3,4,5,6,7,8]]) for i in ids]);E[:,:3,3]*=scale
       val=rpe(G,E)
       if val!=None:errors.append(val)
     along=across=None
     if valid and extended:
      a=gt[ok,1:4];b=est[:,1:4]
      A=a-a.mean(0);B=b-b.mean(0)
      u,_,v=np.linalg.svd(B.T@A);error=B@(u*[1,1,np.sign(np.linalg.det(u@v))])@v*scale-A
      yaw=np.array([r['smooth'] for r in rows])[ok]
      cs=np.cos(yaw);sn=np.sin(yaw)
      along=float(np.sqrt(np.mean((cs*error[:,0]+sn*error[:,1])**2)))
      across=float(np.sqrt(np.mean((-sn*error[:,0]+cs*error[:,1])**2)))
     row=dict(**(dict(along_m=along,across_m=across) if extended else {}),view=view,mode=mode,rc=rc,maps=maps,resets=resets,n=len(gt),tracked=float(ok.mean()),longest=max(map(len,spans),default=0),headland_untracked=int((head&~ok).sum()),headland_n=int(head.sum()),path_ratio=ratio,valid=valid,ate=m.get('ate_m') if valid else None,rpe=float(np.mean(errors)) if errors else None)
     (dst/'score.json').write_text(json.dumps(row));scores.append(row);print(row,flush=True)
    (root/'scores.json').write_text(json.dumps(scores))
