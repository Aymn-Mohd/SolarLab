"""Short 120 Hz dynamic acquisition on the v8 farm. Poses drive separate matched sensor passes."""
import os,sys,time,json,math,traceback
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from isaacsim import SimulationApp
terrain=sys.argv[1];assert terrain in ('flat','rolling')
folder=Path(os.environ.get('SOLAR_DRIVE_ROOT','data/v85'))/('drive-'+terrain)
folder.mkdir(exist_ok=False)
app=SimulationApp(dict(headless=True,multi_gpu=False))
from pxr import UsdGeom as U,UsdPhysics as P,UsdShade as S,Gf,PhysxSchema as X
from isaacsim.core.api import World
from isaacsim.core.prims import Articulation,RigidPrim
from v8.farm import Farm
dt=1/120
world=World(stage_units_in_meters=1.,physics_dt=dt,rendering_dt=1/30)
stage=world.stage
src=Path('data/v8')/('stream-100-5-'+terrain)
farm=Farm(json.loads((src/'run.json').read_text())['config'])
assert json.loads((src/'catalogue.json').read_text())==json.loads(json.dumps(farm.catalogue))
def material(k,mu):
 m=S.Material.Define(stage,'/World/'+k)
 a=P.MaterialAPI.Apply(m.GetPrim());a.CreateStaticFrictionAttr(mu);a.CreateDynamicFrictionAttr(.88*mu);a.CreateRestitutionAttr(0.)
 return m
def shape(obj,xyz,mass,m):
 obj.AddTranslateOp().Set(Gf.Vec3d(*xyz))
 p=obj.GetPrim();P.CollisionAPI.Apply(p)
 S.MaterialBindingAPI.Apply(p).Bind(m,materialPurpose='physics')
 X.PhysxCollisionAPI.Apply(p).CreateContactOffsetAttr(.004)
 if mass:
  P.RigidBodyAPI.Apply(p);P.MassAPI.Apply(p).CreateMassAttr(float(mass))
 return p
def acquire():
 m=material('sand',.85)
 # Match v8 sensor surface samples, fixed triangle diagonal. A static contact apron
 # stays loaded for the duration of physics. Table supports are collision shapes.
 if '--crop-ground' in sys.argv:
  x,y=np.meshgrid(np.arange(-2,17.25,.25),np.arange(0,6.25,.25))
 else:x,y=np.meshgrid(np.arange(-10,25.25,.25),np.arange(-6,17.25,.25))
 z=np.broadcast_to(farm.height(x,y),x.shape);h,w=x.shape
 mesh=U.Mesh.Define(stage,'/World/grade')
 mesh.CreatePointsAttr(np.stack([x,y,z],-1).reshape(-1,3).astype('f').tolist())
 a=np.arange(w*h).reshape(h,w)[:-1,:-1].ravel()
 mesh.CreateFaceVertexIndicesAttr(np.stack([a,a+1,a+w+1,a,a+w+1,a+w],1).ravel().astype('i').tolist())
 mesh.CreateFaceVertexCountsAttr([3]*(2*len(a)));mesh.CreateSubdivisionSchemeAttr('none')
 shape(mesh,(0,0,0),0,m);P.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('none')
 def obstacle(k,c,size,a):
  o=U.Cube.Define(stage,'/World/farm/'+k);o.CreateSizeAttr(1)
  shape(o,c,0,m);o.AddRotateXYZOp().Set(tuple(a));o.AddScaleOp().Set(tuple(size))
 for p in farm.catalogue:
  obstacle(p['id'],p['center'],p['size'],[p['tilt_deg'],0,p['yaw_deg']])
  for foot in p.get('supports',[]):
   h=foot['length']
   obstacle(p['id']+'_'+foot['edge'],[*foot['xy'],foot['ground_z']+h/2],[.07,.07,h],[0,0,0])
 offsets=[(-.22,-.34),(-.22,.34),(.22,-.34),(.22,.34)]
 path='/World/rover'
 P.ArticulationRootAPI.Apply(U.Xform.Define(stage,path).GetPrim())
 cube=U.Cube.Define(stage,path+'/body');cube.CreateSizeAttr(1)
 h=.05+max(farm.height(1+x,3+y) for x,y in offsets)
 shape(cube,(1,3,.24+h),31,m)
 cube.AddScaleOp().Set((.7,.55,.22))
 for j,(x,y) in enumerate(offsets):
  w=U.Cylinder.Define(stage,path+'/wheel'+str(j));w.CreateAxisAttr('Y')
  w.CreateHeightAttr(.09);w.CreateRadiusAttr(.13)
  shape(w,(1+x,3+y,.13+h),1,m)
  J=P.RevoluteJoint.Define(stage,path+'/axle'+str(j));J.CreateAxisAttr('Y')
  J.CreateBody0Rel().SetTargets([cube.GetPath()]);J.CreateBody1Rel().SetTargets([w.GetPath()])
  J.CreateLocalPos0Attr(Gf.Vec3f(x/.7,y/.55,-.11/.22));J.CreateLocalPos1Attr(Gf.Vec3f(0))
  drive=P.DriveAPI.Apply(J.GetPrim(),'angular')
  drive.CreateTypeAttr('force');drive.CreateStiffnessAttr(0);drive.CreateDampingAttr(.12);drive.CreateMaxForceAttr(4.)
 art=world.scene.add(Articulation(path,name='drive'))
 wheels=world.scene.add(RigidPrim(path+'/wheel[0-3]',name='tires',track_contact_forces=True,reset_xform_properties=False))
 world.reset()
 for _ in range(240):world.step(render=False)
 print('SETTLED',art.get_world_poses()[0],art.dof_names,flush=True)
 assert list(art.dof_names)==['axle'+str(i) for i in range(4)]
 wi=[wheels.prim_paths.index(path+'/wheel'+str(j)) for j in range(4)]
 od=np.zeros(3);wh=0;rows=[];last=art.get_world_poses()[0][0].copy()
 assert abs(last[2]-farm.height(1,3)-.24)<.025
 for i in range(120*32):
  if i%120==0 and Path('runs/usage-hold/PAUSED').exists():raise RuntimeError('hold')
  t=i*dt;v=.4*max(0,min(1,t/2,(32-t)/2))
  target=np.full((1,4),v/.13,'f')
  art.set_joint_velocity_targets(target);world.step(render=False)
  q=art.get_joint_velocities()[0].astype(float);vl=.13*q[[1,3]].mean();vr=.13*q[[0,2]].mean()
  u=(vl+vr)/2;od+=dt*np.array([u*np.cos(od[2]),u*np.sin(od[2]),(vr-vl)/.68])
  power=(np.clip(.12*np.rad2deg(target[0]-q),-4,4)*q).clip(0).sum()/.7
  wh+=(25+power)*dt/3600
  if (i+1)%12:continue
  xyz,quat=art.get_world_poses();xyz=xyz[0].astype(float)
  R=Rotation.from_quat(quat[0,[1,2,3,0]])
  pts=wheels.get_world_poses()[0][wi]
  forces=np.linalg.norm(wheels.get_net_contact_forces(dt=dt)[wi],axis=1)
  speed=R.inv().apply(xyz-last)[0]/.1;last=xyz.copy()
  clear=[float(z-.13-farm.height(x,y)) for x,y,z in pts]
  rows.append(dict(t=(i+1)*dt,xyz=xyz.tolist(),rpy=R.as_euler('xyz').tolist(),encoder=od.tolist(),rad_s=q.tolist(),contact_n=forces.tolist(),clearance_m=clear,slip_mps=u-speed,speed_mps=speed,command=v,traction_w=power,battery_wh=wh))
  if len(rows)%50==0:print('CONTACT',len(rows),xyz,wh,flush=True)
 tmp=folder/'trace.tmp';tmp.write_text(json.dumps(rows,allow_nan=False));tmp.replace(folder/'trace.json')
 print('DRIVE_END',len(rows),wh,flush=True)
try:acquire()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
