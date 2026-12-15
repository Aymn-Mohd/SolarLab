import argparse,sys,json,os,time,traceback
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation as Rot
from isaacsim import SimulationApp
pa=argparse.ArgumentParser()
pa.add_argument('--ground',choices=['plain','textured'],default='plain')
pa.add_argument('--terrain',choices=['flat','rolling'],default='flat')
pa.add_argument('--out',type=Path);pa.add_argument('--video',action='store_true')
pa.add_argument('--check',action='store_true')
a=pa.parse_args();gui=not a.out and not a.check
if a.out:a.out.mkdir(exist_ok=False,parents=True)
app=SimulationApp(dict(headless=not gui,width=960,height=540,multi_gpu=False,renderer='RaytracedLighting',anti_aliasing=1))
import omni.usd,omni.replicator.core as rep,carb
from pxr import UsdGeom as U,Usd,Sdf,Gf,UsdLux as L
from v86.ground import rover,bind
from isaacsim.core.utils.viewports import set_camera_view
def run():
 d=Path('data/v86/stages')/a.terrain
 ctx=omni.usd.get_context()
 assert ctx.open_stage(str((d/'site.usda').resolve()),load_set=omni.usd.UsdContextInitialLoadSet.LOAD_NONE)
 for _ in range(12):app.update()
 st=ctx.get_stage();st.SetEditTarget(st.GetSessionLayer())
 frames=json.loads((d/'plan.json').read_text())['frames']
 poses=json.loads((Path('data/v8')/('stream-100-5-'+a.terrain)/'history.json').read_text())
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 sky=L.DomeLight.Get(st,'/World/Sky');sky.CreateTextureFileAttr(Sdf.AssetPath(str(Path('assets/diffuse.exr').resolve())))
 sky.CreateTextureFormatAttr('latlong')
 if a.ground=='textured':bind(st)
 move=rover(st)
 def pose(t):
  t=t%(len(poses)-1);i=int(t);w=t-i
  p,q=[np.array(poses[j]['world']['base']) for j in (i,i+1)]
  if p[3:]@q[3:]<0:q[3:]*=-1
  x=(1-w)*p+w*q
  A=np.eye(4);A[:3,:3]=Rot.from_quat(x[3:]).as_matrix();A[:3,3]=x[:3]
  dist=(1-w)*poses[i]['meters']+w*poses[i+1]['meters']
  nearest=min(frames,key=lambda f:abs(f['frame']-i))
  desired={Sdf.Path('/World/'+k) for k in nearest['tiles']}
  old={p for p in st.GetLoadSet() if str(p).startswith('/World/tile_')}
  if old!=desired:st.LoadAndUnload(list(desired-old),list(old-desired))
  move(A,dist)
  return A
 A=pose(4)
 if not a.out:
  set_camera_view(eye=[4.6,1.65,1.3],target=[2.3,3,.22])
  t=0.;n=0;last=time.monotonic()
  while app.is_running() and not Path('runs/usage-hold/PAUSED').exists():
   now=time.monotonic();t+=min(.1,now-last);last=now;pose(t);app.update();n+=1
   if n==25:
    print('STAGE_READY',flush=True)
    if a.check:break
  return
 cam=U.Camera.Define(st,'/World/Shot');cam.CreateFocalLengthAttr(14)
 cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(11.25)
 tr=cam.AddTransformOp()
 product=rep.create.render_product('/World/Shot',(960,540));rgb=rep.AnnotatorRegistry.get_annotator('rgb');rgb.attach(product)
 for _ in range(15):app.update()
 def shot(name,A,eye,target,n=20):
  def point(q):return Gf.Vec3d(*(A[:3,:3]@q+A[:3,3]))
  tr.Set(Gf.Matrix4d().SetLookAt(point(eye),point(target),Gf.Vec3d(*A[:3,2])).GetInverse())
  for _ in range(n):rep.orchestrator.step(rt_subframes=3,delta_time=0,pause_timeline=True)
  im=rgb.get_data()[:,:,:3].copy();assert im.std()>4
  Image.fromarray(im).save(a.out/name,quality=94)
 shot('ground.png',A,[2,-.97,.68],[.3,0,.04])
 shot('rover.png',A,[0,0,.6],[4,0,.25])
 shot('overview.png',A,[5,-5,5.5],[2,1,0])
 if a.video:
  (a.out/'motion').mkdir()
  for i in range(240):
   if Path('runs/usage-hold/PAUSED').exists():raise RuntimeError('hold')
   A=pose(2+i/20);shot(f'motion/{i:04}.jpg',A,[1.6,-1.12,.78],[0,0,.19],16 if not i else 1)
 print('SAVED',a.out,flush=True)
try:run()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
