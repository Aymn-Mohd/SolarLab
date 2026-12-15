"""No collision API edits. Ground remains loaded while equipment tiles cycle."""
from pathlib import Path
import numpy as np
from pxr import UsdGeom as U,UsdShade as S,Usd,Gf,Sdf
def bind(stage,seed=100,preset='desert',path='/World/Ground',*,atlas=None,bounds=None):
 obj=U.Mesh.Get(stage,path);points=obj.GetPointsAttr().Get()
 # World transform includes the translation of each tile, even on sloping ground.
 A=np.asarray(obj.ComputeLocalToWorldTransform(Usd.TimeCode.Default()))
 xy=np.array(points)@A[:3,:2]+A[3,:2]
 uv=(xy+[14.,12.])/44 if bounds is None else (xy-bounds[:2])/(np.asarray(bounds[2:])-bounds[:2])
 U.PrimvarsAPI(obj).CreatePrimvar('st',Sdf.ValueTypeNames.TexCoord2fArray,U.Tokens.vertex).Set(uv.astype('f').tolist())
 base='/World/GroundPBR';T=Sdf.ValueTypeNames
 mat=S.Material.Define(stage,base)
 def shader(name,id):
  s=S.Shader.Define(stage,base+'/'+name);s.CreateIdAttr(id);return s
 surface=shader('surface','UsdPreviewSurface')
 reader=shader('coords','UsdPrimvarReader_float2')
 reader.CreateInput('varname',T.Token).Set('st')
 for name,key,t in [('color','diffuseColor',T.Color3f),('normal','normal',T.Normal3f),('rough','roughness',T.Float)]:
  file=((Path(atlas) if atlas else Path(f'data/v86/{preset}-{seed}'))/(name+'.jpg')).resolve();assert file.is_file()
  img=shader(name,'UsdUVTexture')
  img.CreateInput('file',T.Asset).Set(Sdf.AssetPath(str(file)))
  img.CreateInput('sourceColorSpace',T.Token).Set('sRGB' if name=='color' else 'raw')
  img.CreateInput('st',T.Float2).ConnectToSource(reader.ConnectableAPI(),'result')
  if name=='normal':
   img.CreateInput('scale',T.Float4).Set((2.,2.,2.,1.));img.CreateInput('bias',T.Float4).Set((-1.,-1.,-1.,0.))
  surface.CreateInput(key,t).ConnectToSource(img.ConnectableAPI(),'r' if name=='rough' else 'rgb')
 mat.CreateSurfaceOutput().ConnectToSource(surface.ConnectableAPI(),'surface')
 S.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(mat)
 print('GROUND_PBR',len(points),seed,preset,flush=True)
def rover(stage):
 import omni.kit.commands as commands
 from pxr import UsdPhysics as P
 ok,c=commands.execute('URDFCreateImportConfig');assert ok
 c.merge_fixed_joints=False;c.fix_base=False;c.import_inertia_tensor=False;c.distance_scale=1.
 import tempfile
 directory=Path(tempfile.mkdtemp(prefix='rover-',dir='runs/v86')).resolve()
 dest=directory/'robot.usd'
 ok,path=commands.execute('URDFParseAndImportFile',urdf_path=str(Path('twin/rover.urdf').resolve()),import_config=c,dest_path=str(dest))
 assert ok and path
 path='/World/Imported'
 stage.DefinePrim(path,'Xform').GetReferences().AddReference(str(dest),'/solarlab')
 stage.Load(path)
 for name,color,part in [('Ochre',(.94,.29,.03),'base_link'),('Rubber',(.04,.039,.038),'wheel_link_')]:
  mat=S.Material.Define(stage,'/World/'+name);s=S.Shader.Define(stage,'/World/'+name+'/surface');s.CreateIdAttr('UsdPreviewSurface')
  s.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).Set(color)
  s.CreateInput('roughness',Sdf.ValueTypeNames.Float).Set(.79);mat.CreateSurfaceOutput().ConnectToSource(s.ConnectableAPI(),'surface')
  for prim in Usd.PrimRange(stage.GetPrimAtPath(path)):
   if prim.GetName().startswith(part):
    S.MaterialBindingAPI.Apply(prim).Bind(mat,bindingStrength=S.Tokens.strongerThanDescendants)

 robot=stage.GetPrimAtPath(path);wheels=[]
 for p in stage.TraverseAll():
  if p.IsA(U.Cube) and 'base_link' in str(p.GetPath()):
   half=U.Cube(p).GetSizeAttr().Get()/2;U.Cube(p).CreateExtentAttr().Set([Gf.Vec3f(-half),Gf.Vec3f(half)])
   U.Cube(p).CreateDisplayColorAttr([(.94,.33,.045)])
  if p.IsA(U.Cylinder) and 'wheel' in str(p.GetPath()):U.Cylinder(p).CreateDisplayColorAttr([(.04,.04,.04)])
 for p in Usd.PrimRange(robot):
  if p.IsA(P.Joint):P.Joint(p).CreateJointEnabledAttr(False)
  if p.HasAPI(P.ArticulationRootAPI):p.RemoveAPI(P.ArticulationRootAPI)
  if p.HasAPI(P.RigidBodyAPI):P.RigidBodyAPI(p).CreateRigidBodyEnabledAttr(False)
  if p.GetName().startswith('wheel_link_'):wheels.append(U.Xformable(p).AddRotateYOp(opSuffix='spin'))
 assert len(wheels)==4,(path,[str(p.GetPath()) for p in Usd.PrimRange(robot)][:30])
 op=U.Xformable(robot).AddTransformOp(opSuffix='replay')
 def move(A,distance):
  op.Set(Gf.Matrix4d(A.T.tolist()))
  for w in wheels:w.Set(float(np.rad2deg(distance/.13)))
 print('URDF',path,len(wheels),flush=True)
 return move
