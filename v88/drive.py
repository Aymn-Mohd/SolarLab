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
p.add_argument('--map',help='with a SolarLab-Maps.usda root: the map to open')
p.add_argument('--config',default='configs/solarlab.yaml',help='Validated SolarLab scenario YAML')
p.add_argument('--robot',default=None,help='Robot profile override from configs/robots/')
p.add_argument('--aa',choices=['fxaa','dlss','dlaa'],default=None,help='Anti-aliasing override (dlaa=4, dlss=3, fxaa=1)')
p.add_argument('--night',action='store_true',help='Night mode (22:00 local hour, dark sky)')
p.add_argument('--weather',choices=['live','clean','dust','wash'])
p.add_argument('--inputs',default='data/maps/rc3/inputs.json')
p.add_argument('--hour',type=int,choices=range(24),default=12)
p.add_argument('--live-weather',action='store_true',help='Fetch real-time Open-Meteo + CAMS weather for the active map')
p.add_argument('--live-hour',type=int,choices=range(24),default=None,help='With --live-weather: preview today Open-Meteo hourly forecast at local hour 0..23')
for opt,value in [('cloud',0.),('wind',.18),('aod',0.),('rain',0.)]:p.add_argument('--'+opt,type=float,default=value)
args=p.parse_args();gui=not args.out and not args.check
if args.night:args.hour=22
aa_op=4
if Path(args.config).is_file():
 from maps.config_schema import load_config
 _cfg=load_config(args.config,robot_override=args.robot,map_override=args.map)
 aa_op=_cfg.scenario.rendering.antialiasing_op
if args.aa:aa_op={'fxaa':1,'dlss':3,'dlaa':4}[args.aa]
if args.out:args.out.mkdir(exist_ok=False,parents=True)
app=SimulationApp(dict(headless=not gui,width=960,height=540,multi_gpu=False,renderer='RaytracedLighting',anti_aliasing=aa_op))
import omni.usd,omni.replicator.core as rep,carb
from isaacsim.core.utils.viewports import set_camera_view
from pxr import UsdGeom as U,Gf
from v86.ground import rover
from v88.site import Site as Park
from maps.farm import Farm
from v8.poses import tum,flip,T,rot,stamp,T0
def guard():
 if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
def Site(root):return (Farm if (Path(root)/'farm.json').exists() else Park)(root)
def run():
 out=args.out;maps=args.root.suffix=='.usda'
 site=None if maps else Site(args.root)
 ctx=omni.usd.get_context();assert ctx.open_stage(str((args.root if maps else site.root/'site.usdc').resolve()))
 st=ctx.get_stage();st.SetEditTarget(st.GetSessionLayer())
 if maps:  # the `map` variant on /World picks the park; select BEFORE first app.update() so Hydra never populates unused PointInstancers
  world=st.GetPrimAtPath('/World');pick=world.GetVariantSet('map');sites=world.GetCustomDataByKey('solarlab:sites')
  if args.map:assert args.map in sites,(args.map,list(sites));pick.SetVariantSelection(args.map)
  current=pick.GetVariantSelection();site=Site(sites[current])
 for _ in range(12):app.update()
 carb.settings.get_settings().set('/rtx/post/histogram/enabled',False)
 if maps:
  from maps.native import Native
  weather=Native(st,current,site,args)
 move=rover(st)
 def place(d,off=0):
  guard();A=site.pose(d,off);move(A,d);return A
 A=place(2.)
 def point(q):return Gf.Vec3d(*(A[:3,:3]@q+A[:3,3]))
 if not out:
  def look():set_camera_view(eye=list(point([2,-1.6,1.3])),target=list(point([0,0,.3])))
  look();t=0.;last=time.monotonic();n=0
  todo=[m for m in sites if m!=current] if maps and args.check else []
  while app.is_running():
   now=time.monotonic();t+=min(now-last,.1);last=now
   if maps and pick.GetVariantSelection()!=current and pick.GetVariantSelection() in sites:
    current=pick.GetVariantSelection();site=Site(sites[current]);t=0.;n=0;A=place(2.);look()
    weather.close();weather=Native(st,current,site,args)
   if maps:weather.update(t)
   place((2+.4*t)%site.length);app.update();n+=1
   if n==30:
    assert st.GetPrimAtPath(f'/World/{current}/Ground' if maps else '/World/Ground') and (st.GetPrimAtPath('/World/Rover') or st.GetPrimAtPath('/World/Imported'))
    print('STAGE_READY',site.preset,flush=True)
    if todo:pick.SetVariantSelection(todo.pop(0))
    elif args.check:break
  return
 def product(name,w,h,focal,depth=False):
  path='/World/'+name;cam=U.Camera.Define(st,path)
  cam.CreateFocalLengthAttr(focal);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(20*h/w)
  cam.CreateClippingRangeAttr((.04,3000. if maps else 200.));tr=cam.AddTransformOp()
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
  step(n);img=ann[0].get_data()[:,:,:3].copy()
  min_std=0.2 if (args.night or (maps and getattr(args,'live_weather',False) and weather.last_el<=0)) else 4.0
  assert img.std()>min_std,(name,float(img.std()))
  Image.fromarray(img).save(out/name,quality=94)
 shot('ground.png',point([2,-1.16,.86]),point([0,0,.19]),20)
 shot('rover.png',point([0,0,.6]),point([4,0,.49]))
 x,y,X,Y=site.layout['bounds'];c=Gf.Vec3d((x+X)/2,(y+Y)/2,1)
 shot('overview.png',c+Gf.Vec3d(.54,-.73,.81)*max(X-x,Y-y),c)
 if maps:
  st.GetPrimAtPath('/World/Beauty').GetAttribute('clippingRange').Set((.04,3000.))
  shot('wide.png',c+Gf.Vec3d(1.,-2.2,.9)*max(X-x,Y-y),c)
  if site.preset=='europe':
   c=Gf.Vec3d(2,33,0);shot('whole.png',c+Gf.Vec3d(70,-135,105),c)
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
  frames.append(dict(frame=i,ns=ns,tag=tag,nav=tum(usd@flip),smooth=float(np.arctan2(A[1,0],A[0,0])),headland=None if maps else False,d=d))
 for i in range(args.pilot):
  capture(i)
  if i%50==0:print('FRAME',i,flush=True)
 for i in range(0,args.pilot,25):capture(i,True)
 (nav/'rgb.txt').write_text(''.join(r['tag']+' rgb/'+r['tag']+'.png\n' for r in frames))
 (nav/'groundtruth.txt').write_text(''.join(r['tag']+' '+' '.join(map(str,r['nav']))+'\n' for r in frames))
 (out/'frames.json').write_text(json.dumps(frames))
 (out/'done.tmp').write_text(json.dumps(dict(layout=site.hash,seed=site.seed,preset=site.preset,n=len(frames),queries=queries,offset_m=.24,wall_s=time.monotonic()-start,source='Isaac RTX 20 Hz prescribed map route, UGV Ratel X replay' if maps else 'Isaac RTX 20 Hz prescribed straight row, UGV Ratel X replay',profile='Maps RC3' if maps else 'v0.8.8-dev')))
 (out/'done.tmp').replace(out/'done.json')
try:run()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
