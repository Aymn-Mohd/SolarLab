"""Within-site offset retrieval, fixed paired indices. No poses in the model."""
from pathlib import Path
import sys,json,hashlib,cv2,time
from v6.vpr import model,encode,torch,F
m=model('boq').eval().cuda()
for arg in sys.argv[1:]:
 d=Path(arg);done=json.loads((d/'done.json').read_text())
 frames=json.loads((d/'frames.json').read_text());ids=done['queries']
 files=[d/'nav/rgb'/(frames[i]['tag']+'.png') for i in ids]+[d/'nav/queries'/f'{i}.png' for i in ids]
 digest=hashlib.sha256();start=time.monotonic();features=[]
 for k in range(0,len(files),4):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  a=[cv2.imread(str(f))[:,:,::-1].copy() for f in files[k:k+4]]
  for img in a:digest.update(img.tobytes())
  features.append(encode(m,'boq',a,'cuda'))
 v=F.normalize(torch.cat(features));n=len(ids);pred=(v[n:]@v[:n].T).argmax(1)
 report=dict(method='pretrained BoQ ResNet50',seed=done['seed'],preset=done['preset'],queries=n,correct=int((pred==torch.arange(n)).sum()),recall1=float((pred==torch.arange(n)).float().mean()),offset_m=done['offset_m'],spacing_m=.5,seconds=time.monotonic()-start,sha256=digest.hexdigest(),pred=pred.tolist(),torch_peak_bytes=torch.cuda.max_memory_allocated())
 with (d/'boq.json').open('x') as f:json.dump(report,f)
 print(report,flush=True)
