"""Bake the CPU catalogue, terrain and measured optical frames into a time-sampled USD stage."""
from pathlib import Path
import json,sys,numpy as np
from .poses import T,flip,Rot,Gf,U,Usd
from .farm import Farm
def ground(d):
 farm=Farm(json.loads((d/'run.json').read_text())['config'])
 x,y=np.meshgrid(np.arange(-10,25.25,.25),np.arange(-6,31.25,.25))
 return x,y,np.broadcast_to(farm.height(x,y),x.shape)
def bake(d):
 stage=Usd.Stage.CreateNew(str((d/'farm.usda').absolute()))
 U.SetStageMetersPerUnit(stage,1);U.SetStageUpAxis(stage,U.Tokens.z)
 world=U.Xform.Define(stage,'/World');stage.SetDefaultPrim(world.GetPrim())
 x,y,z=ground(d);h,w=x.shape
 mesh=U.Mesh.Define(stage,'/World/Ground')
 mesh.CreatePointsAttr(np.stack([x,y,z],axis=-1).reshape(-1,3).astype('f').tolist())
 a=np.arange(w*h).reshape(h,w)[:-1,:-1].ravel()
 mesh.CreateFaceVertexIndicesAttr(np.stack([a,a+1,a+1+w,a+w],axis=1).ravel().astype('i').tolist())
 mesh.CreateFaceVertexCountsAttr([4]*len(a));mesh.CreateSubdivisionSchemeAttr('none');mesh.CreateDisplayColorAttr([(.59,.39,.19)])
 def box(path,pos,size,angles,color):
  obj=U.Cube.Define(stage,path);obj.CreateSizeAttr(1);obj.AddTranslateOp().Set(tuple(pos));obj.AddRotateXYZOp().Set(tuple(angles));obj.AddScaleOp().Set(tuple(size));obj.CreateDisplayColorAttr([color])
 for p in json.loads((d/'catalogue.json').read_text()):
  path='/World/'+p['id']
  box(path,p['center'],p['size'],[p['tilt_deg'],0,p['yaw_deg']],(.03,.09,.17) if p['kind']=='panel' else (.45,.46,.49))
  for part in p.get('supports',[]):box(path+'_'+part['edge'],[*part['xy'],part['ground_z']+part['length']/2],[.07,.07,part['length']],[0]*3,(.3,.3,.3))
 B=U.Xform.Define(stage,'/World/Rover').AddTransformOp()
 box('/World/Rover/body',[0,0,.24],[.7,.55,.22],[0]*3,(.88,.41,.06))
 for i,(xx,yy) in enumerate([(-.22,-.34),(-.22,.34),(.22,-.34),(.22,.34)]):
  wheel=U.Cylinder.Define(stage,f'/World/Rover/w{i}');wheel.CreateAxisAttr('Y');wheel.CreateHeightAttr(.09);wheel.CreateRadiusAttr(.13);wheel.AddTranslateOp().Set((xx,yy,.13));wheel.CreateDisplayColorAttr([(.03,.03,.03)])
 cams={}
 for name in ['nav','inspection','side','thermal']:
  cam=U.Camera.Define(stage,'/World/Rover/'+name);cam.CreateFocalLengthAttr(10);cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(15);cam.CreateClippingRangeAttr((.04,100))
  cams[name]=cam.AddTransformOp()
 from pxr import UsdLux
 light=UsdLux.DistantLight.Define(stage,'/World/Sun');light.CreateIntensityAttr(2200);light.AddRotateXYZOp().Set((38.7558,0,12.895))
 UsdLux.DomeLight.Define(stage,'/World/Sky').CreateIntensityAttr(240)
 rows=json.loads((d/'history.json').read_text())
 stage.SetStartTimeCode(0);stage.SetEndTimeCode(len(rows)-1);stage.SetTimeCodesPerSecond(1e9/(rows[1]['ns']-rows[0]['ns']))
 def mat(v):return T(Rot.from_quat(v[3:]).as_matrix(),v[:3])
 for i,r in enumerate(rows):
  B.Set(Gf.Matrix4d(mat(r['world']['base']).T.tolist()),i)
  for name,op in cams.items():op.Set(Gf.Matrix4d((mat(r['extrinsics'][name])@flip).T.tolist()),i)
 stage.GetRootLayer().Save()
 worst=0
 for i,r in enumerate(rows):
  for name in cams:
   M=np.array(U.Camera.Get(stage,'/World/Rover/'+name).ComputeLocalToWorldTransform(i)).T@flip
   worst=max(worst,float(np.abs(M-mat(r['world'][name])).max()))
 print(d,len(rows),worst);assert worst<1e-8
if __name__=='__main__':
 for name in sys.argv[1:]:bake(Path(name))
