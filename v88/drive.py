"""Headless stills, URDF drive and experimental forward RGB-D clips, or desktop interaction."""
from pathlib import Path
import sys,os,time,json,argparse,traceback
import numpy as np
from PIL import Image
from isaacsim import SimulationApp
p=argparse.ArgumentParser()
p.add_argument('root',type=Path);p.add_argument('--out',type=Path)
p.add_argument('--video',action='store_true');p.add_argument('--pilot',type=int,default=0)
p.add_argument('--check',action='store_true')
args=p.parse_args();gui=not args.out and not args.check
if args.out:args.out.mkdir(exist_ok=False,parents=True)
app=SimulationApp(dict(headless=not gui,width=960,height=540,multi_gpu=False,renderer='RaytracedLighting',anti_aliasing=1))
import omni.usd,omni.replicator.core as rep,carb
from isaacsim.core.utils.viewports import set_camera_view
from pxr import UsdGeom as U,Usd,Gf
from v86.ground import rover
from v88.site import Site
from v8.poses import tum,flip,T,rot,stamp,T0
def guard():
 if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
def run():
 site=Site(args.root);out=args.out
 ctx=omni.usd.get_context();assert ctx.open_stage(str((site.root/'site.usdc').resolve()))
 for _ in range(12):app.update()
 st=ctx.get_stage();st.SetEditTarget(st.GetSessionLayer())
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 move=rover(st)
 def place(d,off=0):
  guard();A=site.pose(d,off);move(A,d);return A
 A=place(2.)
 def point(q):return Gf.Vec3d(*(A[:3,:3]@q+A[:3,3]))
 if not out:
  set_camera_view(eye=list(point([2,-1.6,1.3])),target=list(point([0,0,.3])))
  t=0.;last=time.monotonic();n=0
  while app.is_running():
   now=time.monotonic();t+=min(now-last,.1);last=now
   place((2+.4*t)%site.length);app.update();n+=1
   if n==30:
    print('STAGE_READY',site.preset,flush=True)
    if args.check:break
  return
 def product(name,w,h,focal,depth=False):
  path='/World/'+name;cam=U.Camera.Define(st,path)
  cam.CreateFocalLengthAttr(focal);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(20*h/w)
  cam.CreateClippingRangeAttr((.04,200.));tr=cam.AddTransformOp()
  rp=rep.create.render_product(path,(w,h))
  sensors=[rep.AnnotatorRegistry.get_annotator(k) for k in (['rgb','distance_to_image_plane'] if depth else ['rgb'])]
  for a in sensors:a.attach(rp)
  for _ in range(10):app.update()
  return tr,rp,sensors
 def step(n):
  for _ in range(n):rep.orchestrator.step(rt_subframes=3 if n>1 else 1,delta_time=0,pause_timeline=True)
 tr,rp,ann=product('Beauty',960,540,13.)
 def shot(name,eye,target,n=12):
  tr.Set(Gf.Matrix4d().SetLookAt(eye,target,Gf.Vec3d(0,0,1)).GetInverse())
  step(n);img=ann[0].get_data()[:,:,:3].copy();assert img.std()>4
  Image.fromarray(img).save(out/name,quality=94)
 shot('ground.png',point([2,-1.16,.86]),point([0,0,.19]),20)
 shot('rover.png',point([0,0,.6]),point([4,0,.49]))
 x,y,X,Y=site.layout['bounds'];c=Gf.Vec3d((x+X)/2,(y+Y)/2,1)
 shot('overview.png',c+Gf.Vec3d(.54,-.73,.81)*max(X-x,Y-y),c)
 print('STILLS',site.preset,flush=True)
 if args.video:
  (out/'motion').mkdir()
  for i in range(160):
   A=place(1+.02*i)
   shot(f'motion/{i:04}.jpg',point([2.2,-1.12,.86]),point([0,0,.25]),14 if not i else 2)
 for a in ann:a.detach(rp)
 rp.destroy()
 if not args.pilot:return
 tr,rp,ann=product('Pilot',320,240,10.,True)
 nav=out/'nav'
 for folder in ['rgb','depth','queries']:(nav/folder).mkdir(parents=True)
 frames=[];queries=[];start=time.monotonic()
 assert .55+.02*args.pilot<site.length
 def capture(i,query=False):
  d=.55+.02*i;A=place(d,.24 if query else 0.)
  usd=A@T(rot('z',-np.pi/2)@rot('x',np.pi/2),[0,0,.6])
  tr.Set(Gf.Matrix4d(usd.T.tolist()))
  step(15 if i==0 else 3 if query else 2)
  ns=T0+i*50000000;tag=stamp(ns)
  img=ann[0].get_data()[:,:,:3].copy();assert img.std()>4
  if query:
   Image.fromarray(img).save(nav/'queries'/f'{i}.png');queries.append(i);return
  z=ann[1].get_data().reshape(240,320)
  depth=np.where((z>.04)&(z<13),5000*z,0).astype('uint16')
  assert np.count_nonzero(depth)>1000
  Image.fromarray(depth).save(nav/'depth'/(tag+'.png'),compress_level=1)
  Image.fromarray(img).save(nav/'rgb'/(tag+'.png'),compress_level=1)
  frames.append(dict(frame=i,ns=ns,tag=tag,nav=tum(usd@flip),smooth=float(site.yaw),headland=False,d=d))
 for i in range(args.pilot):
  capture(i)
  if i%50==0:print('FRAME',i,flush=True)
 for i in range(0,args.pilot,25):capture(i,True)
 (nav/'rgb.txt').write_text(''.join(r['tag']+' rgb/'+r['tag']+'.png\n' for r in frames))
 (nav/'groundtruth.txt').write_text(''.join(r['tag']+' '+' '.join(map(str,r['nav']))+'\n' for r in frames))
 (out/'frames.json').write_text(json.dumps(frames))
 (out/'done.tmp').write_text(json.dumps(dict(layout=site.hash,seed=site.seed,preset=site.preset,n=len(frames),queries=queries,offset_m=.24,wall_s=time.monotonic()-start,source='Isaac RTX 20 Hz prescribed straight row, URDF replay',profile='v0.8.8-dev')))
 (out/'done.tmp').replace(out/'done.json')
try:run()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
