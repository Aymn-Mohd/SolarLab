"""Isaac PhysX wheeled skid rover. Parallel independent lanes, no perception benchmarking."""
from isaacsim import SimulationApp
app=SimulationApp(dict(headless=True,multi_gpu=False))
from pxr import UsdGeom as U,UsdPhysics as P,UsdShade as S,Gf,PhysxSchema as X
from isaacsim.core.api import World
from isaacsim.core.prims import Articulation,RigidPrim
import numpy as np,math,json,sys,os
from pathlib import Path
from scipy.spatial.transform import Rotation
dt=1/120
root=Path('data/v8')/sys.argv[1];root.mkdir(exist_ok=False)
world=World(stage_units_in_meters=1.,physics_dt=dt,rendering_dt=1/30)
stage=world.stage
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
def surface(k,x,y):
 return dict(flat=0.,uphill=.055*x,downhill=-.055*x,cross=.06*y,ruts=.025*math.sin(5*x)*math.cos(3*y),wet=0.)[k]
cases=['flat','uphill','downhill','cross','ruts','wet']
offsets=[(-.22,-.34),(-.22,.34),(.22,-.34),(.22,.34)]
def build(i,k):
 y0=i*10.;path='/World/r'+str(i)
 mu=.23 if k=='wet' else .85
 m=material('mat'+str(i),mu)
 # Tangent boxes avoid triangle-face material lookups in PhysX.
 nx,ny=(110,35) if k=='ruts' else ((1,1) if '--planar-lanes' in sys.argv else (55,35))
 dx,dy=11/nx,7/ny
 for ii in range(nx):
  x=-2+(ii+.5)*dx
  for jj in range(ny):
   y=-3+(jj+.5)*dy
   sx=(surface(k,x+dx/2,y)-surface(k,x-dx/2,y))/dx
   sy=(surface(k,x,y+dy/2)-surface(k,x,y-dy/2))/dy
   normal=np.array([-sx,-sy,1]);normal/=np.linalg.norm(normal)
   mesh=U.Cube.Define(stage,f'/World/road{i}/p{ii}_{jj}');mesh.CreateSizeAttr(1)
   thick=1. if nx==1 else .1
   shape(mesh,np.array([x,y0+y,surface(k,x,y)])-thick*.5*normal,0,m)
   mesh.AddRotateXYZOp().Set((math.degrees(math.atan(sy)),-math.degrees(math.atan(sx)),0))
   mesh.AddScaleOp().Set((dx*math.hypot(1,sx)+.001,dy*math.hypot(1,sy)+.001,thick))
 P.ArticulationRootAPI.Apply(U.Xform.Define(stage,path).GetPrim())
 cube=U.Cube.Define(stage,path+'/body');cube.CreateSizeAttr(1)
 h=.05+max(surface(k,x,y) for x,y in offsets)
 shape(cube,(0,y0,.24+h),31,m)
 # Convert revolute anchors through the scaled chassis.
 cube.AddScaleOp().Set((.7,.55,.22))
 for j,(x,y) in enumerate(offsets):
  w=U.Cylinder.Define(stage,path+'/wheel'+str(j));w.CreateAxisAttr('Y')
  w.CreateHeightAttr(.09);w.CreateRadiusAttr(.13)
  shape(w,(x,y0+y,.13+h),1,m)
  J=P.RevoluteJoint.Define(stage,path+'/axle'+str(j));J.CreateAxisAttr('Y')
  J.CreateBody0Rel().SetTargets([cube.GetPath()]);J.CreateBody1Rel().SetTargets([w.GetPath()])
  J.CreateLocalPos0Attr(Gf.Vec3f(x/.7,y/.55,-.11/.22));J.CreateLocalPos1Attr(Gf.Vec3f(0))
  drive=P.DriveAPI.Apply(J.GetPrim(),'angular')
  drive.CreateTypeAttr('force');drive.CreateStiffnessAttr(0);drive.CreateDampingAttr(.12);drive.CreateMaxForceAttr(4.)
for i,k in enumerate(cases):build(i,k)
art=world.scene.add(Articulation('/World/r[0-5]',name='rovers'))
wheels=world.scene.add(RigidPrim('/World/r[0-5]/wheel[0-3]',name='wheels',track_contact_forces=True,reset_xform_properties=False))
world.reset()
def run():
 for _ in range(240):world.step(render=False)
 print('ACTUAL',art.prim_paths,art.dof_names,art.get_world_poses()[0],flush=True)
 assert art.num_dof==4
 ix=np.array([int(x[-1]) for x in art.prim_paths])
 wi=[wheels.prim_paths.index(p+'/wheel'+str(j)) for p in art.prim_paths for j in range(4)]
 od=np.zeros((6,3));wh=np.zeros(6);traj=[[] for _ in cases];last=art.get_world_poses()[0].copy()
 for step in range(120*15):
  t=step*dt;v=.4*max(0,min(1,t/2,(15-t)/2));omega=.15*max(0,min(1,t-5,11-t))
  target=np.array([(v-omega*y)/.13 for x,y in offsets],dtype='f')
  art.set_joint_velocity_targets(np.tile(target,(6,1)))
  world.step(render=False)
  q=art.get_joint_velocities().astype(float);vl=.13*q[:,[1,3]].mean(1);vr=.13*q[:,[0,2]].mean(1)
  u=(vl+vr)/2;od[:,0]+=u*np.cos(od[:,2])*dt;od[:,1]+=u*np.sin(od[:,2])*dt;od[:,2]+=(vr-vl)*dt/.68
  # Angular drive damping in N m per degree/s. Estimated motor effort, no regeneration.
  power=(np.clip(.12*np.rad2deg(target-q),-4,4)*q).clip(0).sum(1)/.7
  wh+=(25+power)*dt/3600
  if (step+1)%12:continue
  xyz,quat=art.get_world_poses();R=Rotation.from_quat(quat[:,[1,2,3,0]])
  angles=R.as_euler('xyz')
  pts=wheels.get_world_poses()[0][wi].reshape(6,4,3)
  contact=np.linalg.norm(wheels.get_net_contact_forces(dt=dt)[wi].reshape(6,4,3),axis=2)
  speed=R.inv().apply(xyz-last)[:,0]/.1;last=xyz.copy()
  for j,i in enumerate(ix):
   k=cases[i];y0=i*10
   clearance=[z-.13-surface(k,x,y-y0) for x,y,z in pts[j]]
   traj[i].append(dict(t=(step+1)*dt,xyz=(xyz[j]-[0,y0,0]).tolist(),rpy=angles[j].tolist(),encoder=od[j].tolist(),rad_s=q[j].tolist(),contact_n=contact[j].tolist(),clearance_m=clearance,slip_mps=u[j]-speed[j],speed_mps=speed[j],command=v,traction_w=power[j],battery_wh=wh[j]))
 for k,tr in zip(cases,traj):
  (root/(k+'.json')).write_text(json.dumps(tr,allow_nan=False))
  print('END',k,tr[-1]['xyz'],tr[-1]['encoder'],tr[-1]['battery_wh'],flush=True)
try:run()
except BaseException:
 import traceback
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
