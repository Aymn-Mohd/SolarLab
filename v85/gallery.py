"""Four complete corridors, offset repeated traversals. Compact local RGB, no pose input to VPR."""
from pathlib import Path
import sys,json,os,hashlib,traceback,time
import numpy as np
from isaacsim import SimulationApp
from PIL import Image
app=SimulationApp(dict(headless=True,renderer='RaytracedLighting',multi_gpu=False,width=640,height=480,anti_aliasing=1))
import omni.usd,carb,omni.replicator.core as rep
from pxr import UsdGeom as U,Gf
def capture(seed):
 assert seed in (100,101)
 d=Path(f'data/v8/stream-{seed}-5-flat')
 assert omni.usd.get_context().open_stage(str((d/'farm.usda').resolve()))
 for _ in range(10):app.update()
 st=omni.usd.get_context().get_stage();st.SetEditTarget(st.GetSessionLayer())
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 cam=U.Camera.Define(st,'/World/Forward');cam.CreateFocalLengthAttr(10);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(15)
 cam.CreateClippingRangeAttr((.04,60));pose=cam.AddTransformOp()
 rp=rep.create.render_product('/World/Forward',(320,240))
 a=rep.AnnotatorRegistry.get_annotator('rgb');a.attach(rp)
 rng=np.random.default_rng([seed,825])
 for case in ['plain','service']:
  folder=Path(f'data/v85/vpr/{seed}-{case}')
  if case=='service':
   for k in range(4):
    x=16.7+rng.uniform(-.25,.25);y=k*6+4.5
    h=rng.uniform(1.35,2.3)
    def add(label,c,size,color):
     o=U.Cube.Define(st,f'/World/Service{k}/'+label);o.CreateSizeAttr(1)
     o.AddTranslateOp().Set(tuple(c));o.AddScaleOp().Set(tuple(size));o.CreateDisplayColorAttr([color])
    add('inverter',[x,y,h/2],[.72,1.5,h],(.78,.79,.74))
    for j in range(rng.integers(3,11)):add('vent'+str(j),[x-.38,y-.25,.28+j*.068],[.05,.59,.035],(.06,.065,.065))
    add('door',[x-.38,y+.38,.62*h],[.045,.48,.34],(.14,.17,.18))
    add('plinth',[x,y,.07],[1.,1.9,.14],(.32,.31,.29))
    add('hood',[x,y,h],[.86,1.65,.08],(.18,.17,.16))
  if (folder/'route.json').exists():continue
  folder.mkdir(parents=True,exist_ok=True)
  start=time.monotonic();sha=hashlib.sha256()
  poses=[[j*.5,k*6+3+q*.25,k] for q in range(2) for k in range(4) for j in range(28)]
  for i,(x,y,k) in enumerate(poses):
   if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
   pose.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(x,y,.6),Gf.Vec3d(x+1,y,.6),Gf.Vec3d(0,0,1)).GetInverse())
   for _ in range(10 if i==0 else 3 if i%28==0 else 1):rep.orchestrator.step(rt_subframes=3,delta_time=0,pause_timeline=True)
   rgb=a.get_data()[:,:,:3].copy()
   if i and np.array_equal(rgb,last):raise ValueError('stale frame')
   last=rgb;sha.update(rgb.tobytes())
   Image.fromarray(rgb).save(folder/f'{i:04}.png',compress_level=1)
  row=dict(gallery=poses[:112],query=poses[112:],seed=seed,case=case,rgb_hash=sha.hexdigest(),source='Isaac RTX forward, 0.25m offset, 0.5m spacing',seconds=time.monotonic()-start)
  (folder/'route.json').write_text(json.dumps(row));print('GALLERY',folder,row['seconds'],flush=True)
 a.detach(rp);rp.destroy()
try:capture(int(sys.argv[1]))
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
