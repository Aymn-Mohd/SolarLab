"""Isolated process per residency policy. Same optics, pose sequence and close range."""
from pathlib import Path
import sys,json,time,os,resource,hashlib,traceback
import numpy as np
from v87.storage import save
from scipy.spatial.transform import Rotation
from isaacsim import SimulationApp
site,mode=sys.argv[1:3]
assert mode in ('full','repeat','stream','restart') and '/' not in site
d=Path(os.environ.get('SOLAR_TILE_DIR','data/v85/tiles'))/site
fast='--fast-stream' in sys.argv
plan=json.loads((d/'plan.json').read_text())
out=d/mode;out.mkdir(exist_ok=True)
start=time.monotonic()
app=SimulationApp(dict(headless=True,renderer='RaytracedLighting',multi_gpu=False,width=320 if fast else 640,height=240 if fast else 480,anti_aliasing=1))
import omni.usd,omni.replicator.core as rep,carb
from pxr import UsdGeom as U,Usd,Gf,Sdf
def run():
 ctx=omni.usd.get_context()
 assert ctx.open_stage(str((d/'site.usda').resolve()),load_set=omni.usd.UsdContextInitialLoadSet.LOAD_NONE)
 for _ in range(12):app.update()
 st=ctx.get_stage();assert not st.GetLoadSet()
 st.SetEditTarget(st.GetSessionLayer())
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 cam=U.Camera.Get(st,'/World/Cam');transform=cam.GetPrim().GetAttribute('xformOp:transform')
 rp=rep.create.render_product('/World/Cam',(320,240))
 ann=[rep.AnnotatorRegistry.get_annotator(k) for k in ['rgb','distance_to_camera','instance_id_segmentation']]
 for a in ann:a.attach(rp)
 labels={k:i for i,k in enumerate(plan['ids'])}
 rows=[];first=None;initial=True
 manifest=hashlib.sha256((d/'plan.json').read_bytes()).hexdigest()
 for j,f in enumerate(plan['frames']):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  path=out/('%04d.npz'%j)
  if path.exists():
   with np.load(path) as a:row=json.loads(str(a['record']))
   assert row['plan']==manifest and row['ns']==f['ns']
   rows.append(row);continue
  tic=time.monotonic()
  wanted=set(Sdf.Path('/World/'+k) for k in (plan['tiles'] if mode in ['full','repeat'] else f['tiles']))
  old=set(st.GetLoadSet())
  if old!=wanted:st.LoadAndUnload(list(wanted-old),list(old-wanted))
  assert set(st.GetLoadSet())==wanted
  m=np.eye(4);m[:3,:3]=Rotation.from_quat(f['pose'][3:]).as_matrix();m[:3,3]=f['pose'][:3]
  transform.Set(Gf.Matrix4d((m@np.diag([1.,-1.,-1.,1.])).T.tolist()))
  b=np.array(cam.ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
  assert np.max(np.abs(b@np.diag([1.,-1.,-1.,1.])-m))<1e-7
  if initial:
   for _ in range(8):app.update()
  count=12 if initial else 4
  if fast:rep.orchestrator.step(rt_subframes=3*count,delta_time=0,pause_timeline=True)
  else:
   for _ in range(count):rep.orchestrator.step(rt_subframes=3,delta_time=0,pause_timeline=True)
  rgb,z,ids=[a.get_data() for a in ann]
  z=z.reshape(240,320);mask=ids['data'].reshape(z.shape)
  lut=ids['info']['idToLabels']
  if fast:
   from v87.remap import remap
   mapped,values=remap(mask,lut,labels)
  else:
   values,ix=np.unique(mask,return_inverse=True);resolved=[]
   for k in values:
    name=str(lut.get(str(int(k)),lut.get(int(k),''))).split('/')[-1]
    if name in labels:resolved.append(labels[name])
    elif int(k) in (0,4294967295):resolved.append(0)
    else:raise RuntimeError(f'unknown {k} {name}')
   mapped=np.asarray(resolved,'u2')[ix].reshape(z.shape)
  if not np.isfinite(z[mapped>0]).all():raise RuntimeError('nonfinite object depth')
  elapsed=time.monotonic()-tic
  if initial:first=time.monotonic()-start;initial=False
  row=dict(plan=manifest,index=j,ns=f['ns'],frame=f['frame'],tiles=len(wanted),loaded=len(wanted-old),released=len(old-wanted),seconds=elapsed,crc=f['crc'],charge_wh=f['charge_wh'],sr=f['sr'][1],watts=f['pv'][1],target=f['target'])
  with path.with_suffix('.tmp').open('wb') as fp:save(fp,'--fast-npz' in sys.argv,record=json.dumps(row),rgb=rgb[:,:,:3],depth=np.where(np.isfinite(z),z,0).astype('f'),mask=mapped)
  path.with_suffix('.tmp').replace(path);rows.append(row)
  if j%10==0:print('FRAME',j,row['tiles'],len(values),round(elapsed,3),flush=True)
  if '--interrupt' in sys.argv and j==10:
   print('CHECKPOINT',j,flush=True);return
 times=np.array([r['seconds'] for r in rows])
 summary=dict(mode=mode,p50_p95_ms=np.percentile(times*1000,[50,95]).tolist(),startup_s=first,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,over_1s=int((times>1).sum()),bytes=sum(f.stat().st_size for f in out.glob('*.npz')),frames=rows)
 tmp=out/'summary.tmp';tmp.write_text(json.dumps(summary));tmp.replace(out/'summary.json')
 print('COMPLETE',site,mode,len(rows),flush=True)
try:run()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
