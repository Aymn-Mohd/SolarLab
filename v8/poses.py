"""ENU metres. Base FLU, USD camera right/up/back, ROS optical right/down/forward."""
import math,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as Rot
from pxr import Usd,UsdGeom as U,Gf
T0=1802678400000000000
def T(R=np.eye(3),p=(0,0,0)):
 a=np.eye(4);a[:3,:3]=R;a[:3,3]=p;return a
def rot(axis,a):return Rot.from_euler(axis,a).as_matrix()
flip=np.diag([1.,-1.,-1.,1.])
def route(hz=2,speed=.4):
 if not (0<speed<=.4 and hz>0 and 1000%hz==0):raise ValueError('speed or clock')
 # Accelerate and decelerate within a straight section, stop once, resume.
 t=0;out=[]
 def part(start,length):
  nonlocal t
  duration=math.ceil(hz*(length/speed+2))/hz
  v=length/(duration-2)
  for j in range(round(duration*hz)):
   u=j/hz
   s=start+(u*u*v/4 if u<2 else length-(duration-u)**2*v/4 if duration-u<2 else v*(u-1))
   out.append(point(t,s));t+=1
 def point(i,s):
  if s<=13:x,y,a=1+s,3,0.
  elif s<=13+3*math.pi:
   a=(s-13)/3;x,y=14+3*math.sin(a),6-3*math.cos(a)
  elif s<=26+3*math.pi:x,y,a=14-(s-13-3*math.pi),9,math.pi
  else:
   b=(s-26-3*math.pi)/3;x,y,a=1-3*math.sin(b),6+3*math.cos(b),math.pi+b
  return [T0+i*(10**9//hz),x,y,a,s]
 part(0,8)
 for _ in range(2*hz):out.append(point(t,8));t+=1
 part(8,18+6*math.pi);out.append(point(t,26+6*math.pi))
 return out
def basepose(x,y,a,farm=None):
 if farm is None:return T(rot('z',a),(x,y,0))
 up=np.array(farm.normal(x,y),float);up/=np.linalg.norm(up)
 left=np.cross(up,[math.cos(a),math.sin(a),0]);left/=np.linalg.norm(left)
 return T(np.stack([np.cross(left,up),left,up],1),[x,y,farm.height(x,y)])
def tum(A):return [*A[:3,3],*Rot.from_matrix(A[:3,:3]).as_quat()]
def stamp(ns):return f'{ns//10**9}.{ns%10**9:09d}'
class Rig:
 def __init__(self,w=320,h=240):
  if (w,h) not in [(320,240),(640,480),(160,120)]:raise ValueError('pinhole profile')
  self.w=w;self.h=h;self.stage=Usd.Stage.CreateInMemory()
  U.SetStageMetersPerUnit(self.stage,1.);U.SetStageUpAxis(self.stage,U.Tokens.z)
  self.base=U.Xform.Define(self.stage,'/Base').AddTransformOp()
  self.cams={}
  for name in ['nav','inspection','thermal','side']:
   cam=U.Camera.Define(self.stage,'/Base/'+name)
   cam.CreateFocalLengthAttr(10);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(15)
   self.cams[name]=cam,cam.AddTransformOp()
 def measure(self,B,yaw):
  self.base.Set(Gf.Matrix4d(B.T.tolist()))
  result={'base':B}
  for name,(cam,op) in self.cams.items():
   az={'nav':-np.pi/2,'inspection':-yaw,'thermal':-yaw,'side':0}[name]
   tilt=0 if name=='nav' else 20
   M=T(rot('z',az)@rot('x',np.deg2rad(90+tilt)),[0,0,.6])
   op.Set(Gf.Matrix4d(M.T.tolist()))
   A=np.array(cam.ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T@flip
   assert np.max(abs(np.linalg.inv(B)@A-M@flip))<1e-9
   result[name]=A
  return result
 def reprojection(self,name,A):
  # Independently project the same world targets via USD frustum and optical K.
  p=np.array([[-.75,.44,2.,1],[0,0,3,1],[1,-.2,2,1]])
  world=p@A.T
  fr=self.cams[name][0].GetCamera(Usd.TimeCode.Default()).frustum
  clip=world@np.array(fr.ComputeViewMatrix()*fr.ComputeProjectionMatrix())
  uv=(clip[:,:2]/clip[:,3:]*[1,-1]+1)*[self.w/2,self.h/2]
  return float(np.linalg.norm(uv-(p[:,:2]/p[:,2:3]*self.w/2+[self.w/2,self.h/2]),axis=1).max())
def rpe(gt,est,scale=1):
 g,e=np.asarray(gt),np.asarray(est)
 if g.shape!=e.shape:raise ValueError('associate poses first')
 arc=np.r_[0,np.linalg.norm(np.diff(g[:,:3,3],axis=0),axis=1).cumsum()]
 vals=[]
 for i,j in enumerate(np.searchsorted(arc,arc+1-1e-7)):
  if j>=len(g):break
  diff=lambda a:a[i,:3,:3].T@(a[j,:3,3]-a[i,:3,3])
  vals.append(np.linalg.norm(diff(g)-scale*diff(e))/(arc[j]-arc[i]))
 return float(np.sqrt(np.mean(np.square(vals)))) if vals else None
if __name__=='__main__':
 p=Path('data/v8/pose');p.mkdir(parents=True,exist_ok=True)
 rig=Rig();log=[];poses=route(10);gt=[];worst=0
 for i,(ns,x,y,a,s) in enumerate(poses):
  B=basepose(x,y,a);m=rig.measure(B,a);gt.append(m['nav'])
  assert np.allclose(m['inspection'][:3,:3],rot('x',np.deg2rad(110))@flip[:3,:3])
  assert np.allclose(m['nav'][:3,2],B[:3,0])
  for k in rig.cams:worst=max(worst,rig.reprojection(k,m[k]))
  log.append(dict(ns=ns,world={k:tum(A) for k,A in m.items()},local={k:tum(np.linalg.inv(B)@m[k]) for k in rig.cams}))
 assert worst<=1 and rpe(gt,gt)<1e-10
 speeds=np.diff(np.array(poses)[:,[3,4]],axis=0)*10
 assert abs(speeds[:,0]).max()<=.134 and abs(speeds[:,1]).max()<=.40001
 for name in m:
  with (p/(name+'.tum')).open('w') as f:
   for r in log:print(stamp(r['ns']),*r['world'][name],file=f)
 (p/'poses.json').write_text(json.dumps(log))
 from v7.plan import route as old
 ref=old()
 for x,y,a,_,_ in ref[::20]:
  a=np.deg2rad(a);assert np.allclose(rig.measure(basepose(x,y,a),a)['inspection'][:3,:3],rot('x',np.deg2rad(110))@flip[:3,:3])
 try:Rig(0,0)
 except ValueError:pass
 else:raise AssertionError
 metrics=dict(n=len(log),max_pixel_error=worst,max_yaw_rate=float(abs(speeds[:,0]).max()),max_speed=float(speeds[:,1].max()),old_route_n=len(ref),self_rpe=rpe(gt,gt))
 print(metrics);(p/'metrics.json').write_text(json.dumps(metrics))
