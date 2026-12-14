"""Paired software gate and cost records. Full and streamed runs are independent processes."""
import json,sys,subprocess,os
from pathlib import Path
from .farm import Farm,TileCache
from .pv import shade,string
import numpy as np
root=Path('data/v8')
def paired(seed,rows,terrain):
 a=[]
 for profile in ('full','stream'):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  path=root/f'{profile}-{seed}-{rows}-{terrain}'
  cmd=[sys.executable,'-m','v8.demo','--out',str(path),'--seed',str(seed),'--rows',str(rows),'--terrain',terrain]
  if profile=='stream':cmd+=['--stream']
  if not (path/'complete.json').exists():subprocess.run(cmd,check=True)
  a.append((path,json.loads((path/'complete.json').read_text())))
 (p,u),(q,v)=a
 for name in ('plant.json','catalogue.json','nav.tum','inspection.tum','base.tum','thermal.tum','side.tum'):
  assert (p/name).read_bytes()==(q/name).read_bytes(),name
 assert u['checksum']==v['checksum'] and u['wh']==v['wh']
 assert v['reloaded'],'target did not unload'
 print('PAIR_OK',seed,rows,terrain,flush=True)
 return dict(seed=seed,rows=rows,terrain=terrain,full=u,stream=v)
def shading(seed):
 farm=Farm(dict(seed=seed,rows=5,columns=12,pitch=6.,terrain='flat'))
 panels=sorted([p for p in farm.catalogue if p['kind']=='panel' and p['row']==1],key=lambda p:p['id'])
 assert len(panels)==12
 result={}
 for name,el,x in [('low',8,-5),('noon',55,-5),('rover1',12,2),('rover2',12,5)]:
  rover=dict(id='rover',center=[x,4,.17],size=[.7,.55,.34],kind='rover')
  scene=farm.catalogue+[rover]
  mask=np.array([shade(p,scene,180,el) for p in panels])
  np.save(root/f'pv/shade-{seed}-{name}.npy',mask)
  clean=string(1-.8*mask);dust=string((1-.8*mask)*.9)
  result[name]=dict(fraction=float(mask.mean()),clean=clean,dust=dust)
 assert result['low']['fraction']>result['noon']['fraction']
 return result
if __name__=='__main__':
 rows=[]
 for s,n,t in [(100,5,'flat'),(101,5,'flat'),(100,5,'rolling'),(101,5,'rolling'),(100,40,'flat'),(100,100,'flat')]:
  rows.append(paired(s,n,t))
  (root/'pairs.json').write_text(json.dumps(rows,indent=2))
 (root/'pv/shade.json').write_text(json.dumps({s:shading(s) for s in (100,101)}))
