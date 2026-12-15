"""Appearance-only E2. One index per gallery, associations made after inference."""
import json,time,os,sys,hashlib,resource
from pathlib import Path
import numpy as np
from v6.vpr import model,encode,read,F,torch,Nearest,retrieval
def checked():
 if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
def score(d,name,device,fast=False,cache=None):
 checked()
 root=Path(os.environ['VPR_RESULTS'])/d.name if 'VPR_RESULTS' in os.environ else d
 if fast and root==d:raise ValueError('set VPR_RESULTS to a fresh output tree')
 root.mkdir(parents=True,exist_ok=True)
 target=root/f'{name}-{device}.json'
 batch=32 if fast and '--batch32' in sys.argv else 4
 if target.exists():return
 start=time.monotonic()
 profile=json.loads((d/'route.json').read_text())
 n=len(profile['gallery'])
 assert len(profile['query'])==n
 images=[read(d,i) for i in range(n*2)]
 h=hashlib.sha256()
 for a in images:h.update(memoryview(a))
 digest=h.hexdigest()
 expected=profile['rgb_hash'];assert digest==expected
 timings=[];delta=None;vram=None
 if name=='thumb':
  nearest=Nearest();nearest.reset()
  matches=[nearest.predict(dict(rgb=a,database=i<n))['index'] for i,a in enumerate(images)][n:]
 else:
  if cache:
   m,delta=cache[0]
  else:
   m=model(name);m.eval()
   ref=encode(m,name,images[:1],'cpu')
   m=m.to(device)
   test=encode(m,name,images[:1],device)
   delta=float((test-ref).abs().max())
   assert torch.isfinite(test).all()
   if cache is not None:cache.append((m,delta))
  features=[]
  for j in range(0,n*2,batch):
   checked()
   tic=time.perf_counter()
   features.append(encode(m,name,images[j:j+batch],device,shared=fast))
   timings.append(time.perf_counter()-tic)
  f=F.normalize(torch.cat(features));assert torch.isfinite(f).all()
  matches=(f[n:]@f[:n].T).argmax(1).tolist()
  if device=='cuda':vram=int(torch.cuda.max_memory_allocated())
 row=dict(**retrieval(profile['gallery'],list(zip(profile['query'],matches)),4),matches=matches,rgb=digest,model=name,device=device,seconds=time.monotonic()-start,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,cuda_bytes=vram,feature_max_abs=delta,batch4_ms=(np.percentile(timings,[50,95])*1000).tolist() if timings else None)
 if fast and batch==32:
  row['batch32_ms']=row.pop('batch4_ms');row['profile']='v0.8.7-dev'
 tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(row));tmp.replace(target)
 print(name,d,row['wrr'],row['recall_at_1'],row['seconds'],flush=True)
if __name__=='__main__':
 fast=bool({'--batch32','--reuse-model'}.intersection(sys.argv));cache=[] if fast else None
 for folder in sys.argv[3:]:
  if not folder.startswith('--'):score(Path(folder),sys.argv[1],sys.argv[2],fast,cache)
