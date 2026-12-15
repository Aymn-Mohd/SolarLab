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
 """Load UGV Ratel X (CC-BY-4.0, FLIGHTCLUB) as the visible inspection rover across all maps.

 Raw USDZ is Y-up centimetres (X=1.195 m width, Y=1.327 m height, Z=1.897 m length, y_min=-0.708 m,
 front along +Z_raw). At scale 0.54 -> 0.645 m wide, 1.024 m long, 0.717 m tall, tires flush at z=0,
 front facing rover +X via RotateZ(+90) @ RotateX(+90). Preserves move(A, distance) API.
 """
 usdz = Path('data/maps/assets/rover/UGV_Ratel_X.usdz').resolve()
 assert usdz.is_file(), f'Missing rover asset: {usdz}'
 path = '/World/Rover'
 root = U.Xform.Define(stage, path)
 op = root.AddTransformOp(opSuffix='replay')

 scale = 0.54
 y_min_m = -0.70759
 body = U.Xform.Define(stage, path + '/RatelX')
 # Applied right-to-left: RotateX(+90) [Y->Z, +Z->-Y] -> RotateZ(+90) [-Y->+X front] -> Scale(0.0054) -> TranslateZ(+0.382)
 body.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.0, -y_min_m * scale))
 body.AddRotateZOp().Set(90.0)
 body.AddRotateXOp().Set(90.0)
 body.AddScaleOp().Set(Gf.Vec3f(scale * 0.01, scale * 0.01, scale * 0.01))
 body.GetPrim().GetReferences().AddReference(str(usdz))

 def move(A, distance):
  op.Set(Gf.Matrix4d(A.T.tolist()))
 print('ROVER UGV_Ratel_X', path, 'scale=', scale, flush=True)
 return move
