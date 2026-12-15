"""Derive RGB comparison floor from independent full repeats before reading streamed pixels."""
from pathlib import Path
import numpy as np,json,sys
def compare(root):
 plan=json.loads((root/'plan.json').read_text())
 base=json.loads((root/'full/summary.json').read_text())
 out={}
 for arm in ['repeat','stream','restart']:
  if not (root/arm/'summary.json').exists() and arm=='restart':continue
  alt=json.loads((root/arm/'summary.json').read_text())
  assert len(base['frames'])==len(alt['frames'])==len(plan['frames'])
  rows=[]
  for i,(a,b) in enumerate(zip(base['frames'],alt['frames'])):
   assert all(a[k]==b[k] for k in ['plan','frame','ns','crc','charge_wh','sr','watts'])
   file='%04d.npz'%i
   with np.load(root/'full'/file) as u,np.load(root/arm/file) as v:
    A=u['mask'];B=v['mask'];rgb=np.abs(u['rgb'].astype(float)-v['rgb'])
    valid=(A==B)&(A>0);depth=np.abs(u['depth']-v['depth'])[valid]
    rows.append(dict(index=i,mae=float(rgb.mean()),max_rgb=float(rgb.max()),miss_px=int((A!=B).sum()),changed_ids=sorted(map(int,set(np.unique(A))^set(np.unique(B)))),max_depth=float(depth.max(initial=0))))
  if arm=='repeat':
   # Additional allowance of one quantization level for a changed BVH.
   limit=1+max(r['mae'] for r in rows)
   (root/'floor.json').write_text(json.dumps(dict(mae_limit=limit,repeat=rows)))
  ok=all(r['mae']<=limit and r['miss_px']==0 and r['max_depth']<=.001 for r in rows)
  out[arm]=dict(ok=ok,mae_limit=limit,mean=float(np.mean([r['mae'] for r in rows])),max_mae=max(r['mae'] for r in rows),pixel_changes=sum(r['miss_px'] for r in rows),id_changes=sum(len(r['changed_ids']) for r in rows),depth_m=max(r['max_depth'] for r in rows),frames=rows)
  print(root.name,arm,{k:v for k,v in out[arm].items() if k!='frames'})
 (root/'comparison.json').write_text(json.dumps(out))
 return all(a['ok'] for a in out.values())
if __name__=='__main__':
 for name in sys.argv[1:]:compare(Path(name))
