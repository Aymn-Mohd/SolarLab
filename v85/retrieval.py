"""Appearance-only E2. One index per gallery, associations made after inference."""
import json,time,os,sys,hashlib,resource
from pathlib import Path
import numpy as np
from v6.vpr import model,encode,read,F,torch,Nearest,retrieval
def checked():
 if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
def score(d,name,device):
 checked();target=d/f'{name}-{device}.json'
 if target.exists():return
 start=time.monotonic()
 profile=json.loads((d/'route.json').read_text())
 n=len(profile['gallery'])
 assert len(profile['query'])==n
 images=[read(d,i) for i in range(n*2)]
 digest=hashlib.sha256(b''.join(a.tobytes() for a in images)).hexdigest()
 expected=profile['rgb_hash'];assert digest==expected
 timings=[];delta=None;vram=None
 if name=='thumb':
  nearest=Nearest();nearest.reset()
  matches=[nearest.predict(dict(rgb=a,database=i<n))['index'] for i,a in enumerate(images)][n:]
 else:
  m=model(name);m.eval()
  ref=encode(m,name,images[:1],'cpu')
  m=m.to(device)
  test=encode(m,name,images[:1],device)
  delta=float((test-ref).abs().max())
  assert torch.isfinite(test).all()
  features=[]
  for j in range(0,n*2,4):
   checked()
   tic=time.perf_counter()
   features.append(encode(m,name,images[j:j+4],device))
   timings.append(time.perf_counter()-tic)
  f=F.normalize(torch.cat(features));assert torch.isfinite(f).all()
  matches=(f[n:]@f[:n].T).argmax(1).tolist()
  if device=='cuda':vram=int(torch.cuda.max_memory_allocated())
 row=dict(**retrieval(profile['gallery'],list(zip(profile['query'],matches)),4),matches=matches,rgb=digest,model=name,device=device,seconds=time.monotonic()-start,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,cuda_bytes=vram,feature_max_abs=delta,batch4_ms=(np.percentile(timings,[50,95])*1000).tolist() if timings else None)
 tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(row));tmp.replace(target)
 print(name,d,row['wrr'],row['recall_at_1'],row['seconds'],flush=True)
if __name__=='__main__':
 for folder in sys.argv[3:]:score(Path(folder),sys.argv[1],sys.argv[2])
