import os,time,json,math,sys,shutil
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
src=(root/'v6/render.py').read_text().split('    for folder in [folder]')[0]
assert src.count('    rp=rep.create_render_product')==0 and src.count('    rp=rep.create.render_product')==1
exec(compile(src+'    return tr,rot,mount,sunrot,light,sky,ann\n','v6-builder','exec'))
def run():
 profile,seed,case,limit=sys.argv[1:5]
 seed=int(seed);limit=int(limit);case=int(case)
 assert seed in (100,101) and profile in ['native','compact'] and case in range(12)
 d=root/'data/v7';poses=json.loads((d/'poses.json').read_text())[:limit]
 e,aligned=([(55,False)]*5+[(a,b) for a in (15,35,55,75) for b in [False,True] if (a,b)!=(55,False)])[case]
 sol=json.loads((d/f'az-{seed}.json').read_text())[str(e)]
 az=(sol['az']+(0 if aligned else 90))%360
 old=root/f'data/v5/rtx/{profile}/{seed}-{case:02}'
 snap=json.loads((old/'snapshot.json').read_text())
 dest=d/('pilot' if limit<5506 else 'dense')/profile/f'{seed}-{case:02}'
 dest.mkdir(exist_ok=True,parents=True)
 tr,rot,mount,sunrot,light,sky,ann=render(old,'e1a')
 sunrot.Set((90-e,0,180-az))
 settings=carb.settings.get_settings()
 exposure={k:settings.get('/rtx/post/'+k) for k in ['histogram/enabled','tonemap/op','tonemap/filmIso','tonemap/cameraShutter','tonemap/fNumber','tonemap/whitepoint','tonemap/exposure']}
 print('EXPOSURE',exposure,flush=True)
 meta=dict(profile=profile,seed=seed,case=case,sr=snap['case']['sr'],azimuth=az,elevation=e,aim='off' if not aligned else 'candidate' if sol['reachable'] else 'closest',source='Isaac RTX',exposure=exposure,hz=20)
 (dest/'config.json').write_text(json.dumps(meta,default=str))
 for k in ['rgb','depth','instance']:(dest/k).mkdir(exist_ok=True)
 start=time.monotonic();prev=None;first=True
 lut=None
 for i,(x,y,yaw,k,t) in enumerate(poses):
  tag=f'{1802678400+t:.9f}'
  paths=[dest/key/(tag+'.png') for key in ['rgb','depth','instance']]
  if paths[0].exists() and all(f.exists() for f in paths):continue
  if i%100==0 and shutil.disk_usage(dest).free<25*2**30:raise RuntimeError('25 GiB reserve')
  tr.Set((x,y,0.));rot.Set((0.,0.,yaw));mount.Set((110.,0.,-yaw))
  if first:
   if i:
    prior=f'{1802678400+poses[i-1][-1]:.9f}.png'
    prev=np.asarray(Image.open(dest/'rgb'/prior))
    print('RESUME',i,flush=True)
   for _ in range(6):rep.orchestrator.step(rt_subframes=4,delta_time=0,pause_timeline=True)
   first=False
  rep.orchestrator.step(rt_subframes=1,delta_time=0,pause_timeline=True)
  rgb,depth,ids=[a.get_data() for a in ann]
  rgb=rgb[:,:,:3]
  for retry in range(3):
   if prev is None or not np.array_equal(prev,rgb):break
   print('REACQUIRE',i,retry,flush=True)
   rep.orchestrator.step(rt_subframes=4,delta_time=0,pause_timeline=True)
   rgb,depth,ids=[a.get_data() for a in ann]
   rgb=rgb[:,:,:3]
  if prev is not None and np.array_equal(prev,rgb):raise RuntimeError(f'stale frame {i}')
  prev=rgb.copy()
  if lut is None:
   import re
   lut=np.zeros(65536,'u1')
   for key,path in ids['info']['idToLabels'].items():
    m=re.search(r'/r(\d+)_p(\d+)/glass',str(path))
    if m:lut[int(key)]=1+int(m[1])*12+int(m[2])
   assert lut.any()
   h,w=rgb.shape[:2];v,u=np.ogrid[:h,:w];denom=(np.sqrt(1+((v+.5-h/2)**2+(u+.5-w/2)**2)/(w/2)**2)).astype('f')
  mask=lut[ids['data'].reshape(h,w)]
  axial=depth/denom
  axial=np.where((axial>0)&(axial<13),axial*5000,0).astype('uint16')
  for file,img in zip(paths[::-1],[mask,axial,rgb]):
   tmp=file.with_suffix('.tmp')
   Image.fromarray(img).save(tmp,format='PNG',compress_level=1)
   tmp.replace(file)
  if i%100==0:print('FRAME',i,round(time.monotonic()-start,3),int(mask.max()),flush=True)
 for key in ['rgb','depth']:
  (dest/(key+'.txt')).write_text(''.join(f'{1802678400+t:.9f} {key}/{1802678400+t:.9f}.png\n' for *_,t in poses))
 (dest/'groundtruth.txt').write_text(''.join(f'{1802678400+t:.9f} {x} {y} .6 0 0 0 1\n' for x,y,_,_,t in poses))
 with (dest/'frames.jsonl').open('w') as f:
  for i,(x,y,yaw,k,t) in enumerate(poses):print(json.dumps(dict(frame=i,sim_ns=1802678400000000000+i*50000000,row_id=k+1 if k>=0 else -1,corridor_id=k,s=x,x=x,y=y,yaw=yaw)),file=f)
 tmp=dest/'done.tmp';tmp.write_text(json.dumps(dict(n=len(poses),elapsed=time.monotonic()-start)));tmp.replace(dest/'done.json')
try:run()
except Exception:
 import traceback
 traceback.print_exc();sys.stdout.flush();sys.stderr.flush();os._exit(1)
app.close()
