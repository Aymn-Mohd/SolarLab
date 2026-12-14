"""One process per trial. Do not feed the tracker reference poses, masks or case labels."""
import os,json,subprocess,sys,time,concurrent.futures,hashlib,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from twin.metrics import trajectory
base=Path('data/v7');out=base/'orb';out.mkdir(parents=True,exist_ok=True)
up=Path('.local/v6/orb').resolve()
os.environ['LD_LIBRARY_PATH']=str(up.parent/'prefix/lib')+':'+os.getenv('LD_LIBRARY_PATH','')
R=Rotation.from_euler('x',110,degrees=True).as_matrix()
def score(seq,txt,mode):
 gt=np.loadtxt(seq/'groundtruth.txt')
 a=np.loadtxt(txt,ndmin=2) if txt.exists() and txt.stat().st_size else np.empty((0,9))
 assert len(a)<=len(gt)
 assert np.max(np.abs(a[:,0]-gt[:len(a),0]),initial=0)<=.02
 ok=a[:,1]==2;idx=np.flatnonzero(ok)
 g=gt[idx]
 e=a[ok][:,[0,2,3,4,5,6,7,8]]
 m=trajectory(g,e,mode=='mono')
 frac=len(g)/len(gt)
 m.update(tracked=frac,complete=len(a)==len(gt),passed=frac>=.90 and len(a)==len(gt),path_m=None,rpe_per_m=None)
 if m['status']=='ok':
  rot=Rotation.from_quat(e[:,4:]).as_matrix()
  path=np.r_[0,np.linalg.norm(np.diff(gt[:,1:4],axis=0),axis=1).cumsum()][idx]
  starts=np.arange(len(path));ends=np.searchsorted(path,path+1-1e-7)
  good=ends<len(idx);i=starts[good];j=ends[good]
  keep=idx[j]-idx[i]==j-i
  i=i[keep];j=j[keep]
  if len(i):
   ref=(g[j,1:4]-g[i,1:4])@R
   pred=m['scale']*np.einsum('nji,nj->ni',rot[i],e[j,1:4]-e[i,1:4])
   m['rpe_per_m']=float(np.sqrt(np.mean((np.linalg.norm(ref-pred,axis=1)/(path[j]-path[i]))**2)))
  m['path_m']=float(np.linalg.norm(np.diff(e[:,1:4],axis=0),axis=1)[np.diff(idx)==1].sum()*m['scale'])
 return m
def trial(job):
 seq,mode,rep,tune=job
 tag=f'{seq.parent.name}-{seq.name}-{mode}-{rep}-{tune}'
 dst=out/tag;dst.mkdir(exist_ok=True)
 done=dst/'score.json'
 if done.exists():return json.loads(done.read_text())
 settings=(Path('data/v6/orb')/(seq.parent.name+'.yaml')).read_text().replace('Camera.fps: 1\n','Camera.fps: 20\n')
 if tune=='sensitive':
  settings=settings.replace('nFeatures: 1000','nFeatures: 1600').replace('iniThFAST: 20','iniThFAST: 12').replace('minThFAST: 7','minThFAST: 5')
 (dst/'camera.yaml').write_text(settings)
 start=time.monotonic()
 with (dst/'run.log').open('w') as f:
  try:rc=subprocess.run([up/'track',up/'Vocabulary/ORBvoc.txt','camera.yaml',mode,seq.resolve(),'pred.txt'],cwd=dst,stdout=f,stderr=f,timeout=1800).returncode
  except subprocess.TimeoutExpired:rc=124
 m=score(seq,dst/'pred.txt',mode)
 log=(dst/'run.log').read_text(errors='replace')
 resets=log.count('New Map created')+log.count('New map created')+log.count('Creation of new map with id')-1
 m.update(tag=tag,profile=seq.parent.name,seed=int(seq.name[:3]),case=int(seq.name[-2:]),mode=mode,repeat=rep,setting=tune,rc=rc,elapsed=time.monotonic()-start,reset_events=log.count('Active map reset recieved'),maps_created=log.count('Creation of new map with id'))
 m['full']=bool(m['passed'] and rc==0 and not m['reset_events'] and m['maps_created']<=1 and m['status']=='ok')
 tmp=dst/'score.tmp';tmp.write_text(json.dumps(m,allow_nan=False));tmp.replace(done)
 print(tag,rc,round(m['tracked'],4),m['full'],round(m['elapsed'],1),flush=True)
 return m
if __name__=='__main__':
 import fcntl
 lock=(out/'lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
  seen=set();pending=[]
  while True:
   for done in sorted((base/'dense').glob('*/10[01]-??/done.json'),key=lambda p:p.stat().st_mtime):
    if done in seen:continue
    seen.add(done)
    for rep in range(5):
     for mode in ['rgbd','mono']:pending.append(pool.submit(trial,(done.parent,mode,rep,'base')))
   for f in pending:
    if f.done():f.result()
   if len(seen)==48 or (not (base/'grid.active').exists()):break
   time.sleep(15)
  for f in pending:f.result()
  for p in ['compact','native']:
   for mode in ['rgbd','mono']:
    seq=base/'dense'/p/'100-00'
    if (seq/'done.json').exists() and not trial((seq,mode,0,'base'))['passed']:trial((seq,mode,0,'sensitive'))
