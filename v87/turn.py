"""Paired 20 Hz turn pilot on a full v8 USD. No v7 file writes."""
import json,sys,math,os,time
from pathlib import Path
import numpy as np
from v87.storage import write_mask
from scipy.spatial.transform import Rotation
from isaacsim import SimulationApp
app=SimulationApp(dict(headless=True,renderer='RaytracedLighting',multi_gpu=False,width=640,height=480,anti_aliasing=1))
import omni.usd,omni.replicator.core as rep,carb
from pxr import UsdGeom as U,Usd,Gf
from PIL import Image
def pilot(extended):
 seed=int(sys.argv[1]);assert seed in [100,101]
 d=Path('data/v8')/f'stream-{seed}-5-flat'
 if extended:
  case=sys.argv[2];assert case in ['plain','service','abrupt','dim']
  ground=sys.argv[sys.argv.index('--ground')+1] if '--ground' in sys.argv else None
  assert ground in (None,'plain','textured')
  out=Path('data/v86')/f'turn-{seed}-{ground}' if ground else Path('data/v85')/f'turn-{seed}-{case}'
 else:
  case='plain';ground=None
  out=Path('data/v8')/sys.argv[2]
 if 'SOLAR_TURN_CHECK' in os.environ:
  out=Path(os.environ['SOLAR_TURN_CHECK'])
 out.mkdir(exist_ok=False)
 assert omni.usd.get_context().open_stage(str((d/'farm.usda').absolute()))
 for _ in range(10):app.update()
 stage=omni.usd.get_context().get_stage()
 if extended:
  if ground=='textured':
   stage.SetEditTarget(stage.GetSessionLayer())
   from v86.ground import bind
   bind(stage,seed)
   stage.SetEditTarget(stage.GetRootLayer())
  from v85.turn_scene import add
  count=add(stage,seed) if case!='plain' else 0
  shutter=100. if case=='dim' else 50.
  settings=carb.settings.get_settings()
  settings.set('/rtx/post/tonemap/cameraShutter',shutter)
  assert settings.get('/rtx/post/tonemap/cameraShutter')==shutter
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 def prop(path):
  attr=stage.GetPrimAtPath(path).GetAttribute('xformOp:transform')
  attr.Clear();return attr
 def matrix(yaw,pitch=0,x=0,y=0,z=0):
  M=np.eye(4);M[:3,:3]=Rotation.from_euler('ZX',[yaw,pitch]).as_matrix();M[:3,3]=[x,y,z];return Gf.Matrix4d(M.T.tolist())
 body=prop('/World/Rover');cams={}
 for k in ['nav','inspection']:
  folder=out/k;folder.mkdir()
  for sub in ['rgb','depth','instance']:(folder/sub).mkdir()
  path='/World/Rover/'+k
  attr=prop(path)
  rp=rep.create.render_product(path,(320,240))
  ann=[rep.AnnotatorRegistry.get_annotator(n) for n in ('rgb','distance_to_camera','instance_id_segmentation')]
  for a in ann:a.attach(rp)
  cams[k]=(folder,attr,ann,U.Camera.Get(stage,path),rp)
 for _ in range(10):app.update()
 y,x=np.ogrid[:240,:320];denom=np.sqrt(1+((y-119.5)**2+(x-159.5)**2)/160**2)
 light=json.loads((d/'plant.json').read_text())[0]['sun']
 beam=np.array([light[k] for k in ['east','north','up']])
 frames=[];last={};start=time.monotonic()
 for i in range(4 if 'SOLAR_TURN_CHECK' in os.environ else 641):
  if Path('runs/usage-hold/PAUSED').exists():raise RuntimeError('usage hold')
  s=.02*i-1.6;angle=np.clip(s/3,0,np.pi)
  x=14+3*np.sin(angle)+min(s,0)-max(s-3*np.pi,0);y=6-3*np.cos(angle)
  smooth=float(angle)
  if case=='abrupt':angle=float(np.floor(2*angle/np.pi+.5)*np.pi/2)
  body.Set(matrix(angle,x=x,y=y))
  cams['nav'][1].Set(matrix(-np.pi/2,np.pi/2,z=.6))
  cams['inspection'][1].Set(matrix(-angle,np.deg2rad(110),z=.6))
  for _ in range(6 if not i else 1):rep.orchestrator.step(rt_subframes=4 if not i else 1,delta_time=0,pause_timeline=True)
  ns=1802678400000000000+i*50000000;tag=f'{ns//10**9}.{ns%10**9:09d}'
  row=dict(frame=i,ns=ns,tag=tag,x=x,y=y,yaw=angle,**(dict(smooth=smooth) if extended else {}),headland=bool(0<smooth<np.pi))
  for name,(dest,attr,ann,cam,rp) in cams.items():
   A=np.array(cam.ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T@np.diag([1.,-1.,-1.,1.])
   assert np.linalg.norm(A[:3,3]-[x,y,.6])<1e-6
   if extended:
    sun=beam
    panel=np.array([0.,-np.sin(np.deg2rad(25)),np.cos(np.deg2rad(25))])
    reflected=2*panel.dot(sun)*panel-sun
    row[name+'_axis_miss_deg']=float(np.rad2deg(np.arccos(np.clip(-A[:3,2].dot(reflected),-1,1))))
   row[name]=[*A[:3,3],*Rotation.from_matrix(A[:3,:3]).as_quat()]
   rgb,z,ids=[a.get_data() for a in ann];rgb=rgb[:,:,:3]
   if name in last and np.array_equal(last[name],rgb):raise ValueError(f'stale {i} {name}')
   last[name]=rgb.copy()
   z=z/denom;depth=np.where((z>.04)&(z<13),z*5000,0).astype('uint16')
   mask=ids['data'].reshape(240,320).astype('uint32')
   if i==0:(dest/'id.json').write_text(json.dumps(ids['info']['idToLabels']))
   for sub,img in [('rgb',rgb),('depth',depth)]:Image.fromarray(img).save(dest/sub/(tag+'.png'),compress_level=1)
   write_mask(dest/'instance'/tag,mask,'--compact-masks' in sys.argv)
  frames.append(row)
  if i%100==0:print('PAIRED',i,round(time.monotonic()-start,2),flush=True)
 for name,(dest,*_) in cams.items():
  (dest/'rgb.txt').write_text(''.join(r['tag']+' rgb/'+r['tag']+'.png\n' for r in frames))
  (dest/'groundtruth.txt').write_text(''.join(r['tag']+' '+' '.join(map(str,r[name]))+'\n' for r in frames))
 (out/'frames.json').write_text(json.dumps(frames));(out/'done.json').write_text(json.dumps(dict(**({"ground":ground} if ground else {}),seed=seed,**(dict(case=case,shutter=shutter,fixtures=count) if extended else {}),n=len(frames),wall_s=time.monotonic()-start,source='Isaac RTX compact 20 Hz full USD')))
def run(extended):
 try:pilot(extended)
 except BaseException:
  import traceback
  traceback.print_exc();sys.stderr.flush();os._exit(1)
 app.close()
