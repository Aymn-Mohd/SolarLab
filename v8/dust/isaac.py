"""Replay the shared particle simulation in Isaac. All stage edits are in memory."""
import os,sys,json,time,hashlib,traceback
from pathlib import Path
import numpy as np
from PIL import Image
from isaacsim import SimulationApp
fast='--fast-dust' in sys.argv
dynamic='--atlas' in sys.argv
ui_test='--ui-check' in sys.argv
gui='--gui' in sys.argv or ui_test;rocky='--rocks' in sys.argv
root=Path('data/v8dust').resolve();folder=root/os.environ.get('DUST_PROFILE','synced')
stagefile=Path('data/v8/stream-100-5-flat/farm.usda').resolve()
drive_rover=gui and os.environ.get('SL_DUST_ROVER')=='1'
if drive_rover:stagefile=Path('data/v86/dust/farm.usda').resolve()
site=json.loads((root/'site.json').read_text());movie=json.loads((folder/'movie.json').read_text())
assert movie['site']==hashlib.sha256(stagefile.read_bytes()).hexdigest()
if not gui:
 out=root/sys.argv[1];out.mkdir(exist_ok=False)
app=SimulationApp(dict(headless=not gui or ui_test,width=960,height=640,renderer='RaytracedLighting',multi_gpu=False,anti_aliasing=1))
import omni.usd,omni.replicator.core as rep,carb
from pxr import UsdGeom as U,UsdShade as S,UsdLux as L,Usd,Gf,Sdf,UsdPhysics as P
from isaacsim.core.utils.viewports import set_camera_view
def main():
 assert omni.usd.get_context().open_stage(str(stagefile))
 for _ in range(12):app.update()
 st=omni.usd.get_context().get_stage()
 st.SetEditTarget(st.GetSessionLayer())
 settings=carb.settings.get_settings();settings.set('/rtx/post/histogram/enabled',False)
 exposure={k:settings.get('/rtx/post/'+k) for k in ('histogram/enabled','tonemap/op','tonemap/filmIso','tonemap/cameraShutter','tonemap/fNumber','tonemap/whitepoint')}
 print('FIXED',exposure,flush=True)
 # Keep the same calibrated glass plane as the generator. No baked image cards.
 T=Sdf.ValueTypeNames
 affected=sorted({k for f in movie['frames'] for k in f['textures']})
 if dynamic:
  from v87.dust import Atlas
  atlas=Atlas(folder,affected)
 def create(p):
  key=p['id'];src=st.GetPrimAtPath('/World/'+key)
  matrix=U.Xformable(src).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
  w,h,t=p['size']
  expected=np.array(p['center'])
  assert np.allclose(matrix.ExtractTranslation(),expected,atol=1e-6)
  obj=U.Mesh.Define(st,'/World/glass_'+key)
  # 0.5 mm render offset prevents coplanar z-fighting. Collision uses physical top face.
  pts=[matrix.Transform(Gf.Vec3d(x,y,.5+.0005/t)) for x,y in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]]
  assert abs((pts[1]-pts[0]).GetLength()-w)<1e-5
  normal=np.cross(np.subtract(pts[1],pts[0]),np.subtract(pts[3],pts[0]));normal/=np.linalg.norm(normal)
  assert np.allclose(normal,[0,-np.sin(np.deg2rad(25)),np.cos(np.deg2rad(25))],atol=1e-6)
  obj.CreatePointsAttr(pts);obj.CreateFaceVertexCountsAttr([4]);obj.CreateFaceVertexIndicesAttr([0,1,2,3]);obj.CreateSubdivisionSchemeAttr('none')
  U.PrimvarsAPI(obj).CreatePrimvar('st',T.TexCoord2fArray,'vertex').Set([(0,0),(1,0),(1,1),(0,1)])
  if fast and key not in affected and key!='r000_p000':
   S.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(mats['r000_p000'][2])
   return
  if dynamic and key in affected:
   i=affected.index(key);n=len(affected)
   U.PrimvarsAPI(obj).GetPrimvar('st').Set([((i+u)/n,v) for u,v in ((0,0),(1,0),(1,1),(0,1))])
  path='/World/DustMat_'+key
  mat=S.Material.Define(st,path)
  def shader(name,typ):
   s=S.Shader.Define(st,path+'/'+name);s.CreateIdAttr(typ);return s
  uv=shader('uv','UsdPrimvarReader_float2');uv.CreateInput('varname',T.Token).Set('st')
  image=shader('texture','UsdUVTexture');tex=image.CreateInput('file',T.Asset);tex.Set(Sdf.AssetPath('dynamic://SolarExperiment' if dynamic and key in affected else str(folder/'clean.png')))
  image.CreateInput('st',T.Float2).ConnectToSource(uv.ConnectableAPI(),'result')
  surf=shader('shader','UsdPreviewSurface')
  surf.CreateInput('diffuseColor',T.Color3f).ConnectToSource(image.ConnectableAPI(),'rgb')
  surf.CreateInput('roughness',T.Float).Set(.52);mat.CreateSurfaceOutput().ConnectToSource(surf.ConnectableAPI(),'surface')
  S.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(mat)
  return tex,obj,mat
 mats={}
 for p in sorted(site['panels'],key=lambda p:p['id']):
  result=create(p)
  if result:mats[p['id']]=result
 sky=L.DomeLight.Get(st,'/World/Sky')
 sky.CreateTextureFileAttr(Sdf.AssetPath(str(Path('assets/diffuse.exr').resolve())))
 sky.CreateTextureFormatAttr(L.Tokens.latlong)
 sky.AddRotateZOp().Set(180)
 sun=L.DistantLight.Get(st,'/World/Sun')
 sun.GetPrim().GetAttribute('xformOp:rotateXYZ').Set((90-movie['config']['elev'],0,180-site['sun']['azimuth']))
 sun.GetIntensityAttr().Set(2200*movie['frames'][0]['direct']/site['sun']['dni'])
 L.DomeLight.Get(st,'/World/Sky').GetIntensityAttr().Set(240*movie['frames'][0]['diffuse']/site['sun']['dhi'])
 def inst(path,color):
  pi=U.PointInstancer.Define(st,path);proto=U.Sphere.Define(st,path+'/unit')
  proto.CreateRadiusAttr(.5);proto.CreateDisplayColorAttr([color]);pi.CreatePrototypesRel().SetTargets([proto.GetPath()]);return pi
 dust=inst('/World/Airborne',(.87,.56,.26))
 rocks=U.Xform.Define(st,'/World/Rocks')
 vertices=[];indices=[];colors=[]
 for r in json.loads((root/'rocks-100.json').read_text())['rocks']:
  rng=np.random.default_rng(100+int(r['id'][-4:]))
  if not fast:o=U.Mesh.Define(st,'/World/Rocks/'+r['id']);o.CreateSubdivisionSchemeAttr('none')
  verts=[];faces=[]
  for j in range(3):
   for i in range(16):
    a=2*np.pi*i/16
    rad=r['d']*.5*(1 if not j else rng.uniform(.68,.94) if j==1 else rng.uniform(.25,.55))
    verts.append((r['x']+rad*np.cos(a),r['y']+rad*np.sin(a),r['z']+r['h']*(0 if not j else rng.uniform(.3,.69) if j==1 else rng.uniform(.72,1.))))
    if j<2:
     k=16*j+i;l=16*j+(i+1)%16
     faces.extend([k,l,k+16,l,l+16,k+16])
    else:faces.extend([32+i,32+(i+1)%16,48])
  verts.append((r['x'],r['y'],r['z']+r['h']))
  if not fast:o.CreatePointsAttr(verts);o.CreateFaceVertexCountsAttr([3]*(len(faces)//3));o.CreateFaceVertexIndicesAttr(faces)
  tint=rng.uniform(.66,1.25);color=(.20*tint,.14*tint,.095*tint)
  if fast:
   indices.extend(k+len(vertices) for k in faces)
   vertices.extend(verts);colors.extend([color]*(len(faces)//3))
  else:o.CreateDisplayColorAttr([color])
 if fast:
  o=U.Mesh.Define(st,'/World/Rocks/All');o.CreateSubdivisionSchemeAttr('none')
  o.CreatePointsAttr(vertices);o.CreateFaceVertexCountsAttr([3]*len(colors));o.CreateFaceVertexIndicesAttr(indices)
  o.CreateDisplayColorPrimvar('uniform').Set(colors)
 rocks.CreateVisibilityAttr().Set('inherited' if rocky else 'invisible')
 active={}
 def apply(f):
  if drive_rover:travel(f)
  rows=f['air'];d=movie['displayDiameter']
  dust.GetProtoIndicesAttr().Set([0]*len(rows));dust.GetPositionsAttr().Set([v[1:4] for v in rows]);dust.GetScalesAttr().Set([(d,)*3 for v in rows])
  if dynamic:
   atlas.apply(f);return
  for key,(tex,obj,mat) in mats.items():
   value=f['textures'].get(key,'clean.png')
   if active.get(key)!=value:
    if value!='clean.png':tex.Set(Sdf.AssetPath(str(folder/value)))
    S.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(mats['r000_p000'][2] if value=='clean.png' else mat)
    active[key]=value
 eye=[1.72,2.96,1.28];target=[1.72,6,1.]
 if gui:
  if drive_rover:
   from v86.ground import rover,bind
   ground=sys.argv[sys.argv.index('--ground')+1] if '--ground' in sys.argv else 'plain'
   assert ground in ('plain','textured')
   if ground=='textured':bind(st)
   st.GetPrimAtPath('/World/Rover').SetActive(False)
   move=rover(st)
   def travel(f):
    distance=f['tick']/30*.4
    A=np.eye(4);A[:3,3]=[1+min(distance,26-distance),3,0]
    if distance>13:A[0,0]=A[1,1]=-1
    move(A,distance)
   eye=[4.5,1.1,1.7];target=[2,4.6,.6]
  set_camera_view(eye=eye,target=target)
  import omni.ui as ui
  win=ui.Window('SolarLab | Deposited dust',width=390,height=164)
  state={'i':0,'play':True}
  def jump(name):
   state.update(i=next(i for i,f in enumerate(movie['frames']) if f.get('name')==name),play=False)
  with win.frame:
   with ui.VStack():
    label=ui.Label('Loading')
    with ui.HStack():
     ui.Button('Play / pause',clicked_fn=lambda:state.update(play=not state['play']))
     ui.Button('Clean',clicked_fn=lambda:jump('clean'))
     ui.Button('Settled',clicked_fn=lambda:jump('settled'))
     ui.Button('Wash',clicked_fn=lambda:jump('washed'))
    ui.Button('Toggle rocks',clicked_fn=lambda:rocks.GetVisibilityAttr().Set('inherited' if rocks.GetVisibilityAttr().Get()=='invisible' else 'invisible'))
  last=0;shown=-1
  print('DUST_STAGE_READY',flush=True)
  if ui_test:
   for key in ['clean','airborne','settled','washed']:
    jump(key);apply(movie['frames'][state['i']]);app.update()
   print('DUST_UI_CHECK_OK',flush=True)
   return
  while app.is_running() and not Path('runs/usage-hold/PAUSED').exists():
   if state['play'] and time.monotonic()-last>.1:
    last=time.monotonic();state['i']=(state['i']+1)%len(movie['frames'])
    if state['i']==len(movie['frames'])-1:state['play']=False
   if shown!=state['i']:
    shown=state['i'];f=movie['frames'][shown];apply(f)
    label.text=f"t {f['tick']/30:.1f} s   |   glass {1000*f['retained']:.2f} g   |   P001 {f['dc']:.1f} W"
   app.update()
  return
 cam=U.Camera.Define(st,'/World/DustCamera');cam.CreateHorizontalApertureAttr(20);cam.CreateVerticalApertureAttr(13.3333);cam.CreateFocalLengthAttr(17)
 mat=Gf.Matrix4d().SetLookAt(Gf.Vec3d(*eye),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse()
 pose=cam.AddTransformOp();pose.Set(mat)
 rp=rep.create.render_product('/World/DustCamera',(960,640));ann=rep.AnnotatorRegistry.get_annotator('rgb');ann.attach(rp)
 for _ in range(10):app.update()
 def step(count,sub):
  if fast:rep.orchestrator.step(rt_subframes=count*sub,delta_time=0,pause_timeline=True)
  else:
   for _ in range(count):rep.orchestrator.step(rt_subframes=sub,delta_time=0,pause_timeline=True)
 def shot(key,f):
  apply(f)
  step(45 if key in ("washed","rocks","sand","clean","settled") else 18,4)
  image=ann.get_data()[:,:,:3].copy()
  Image.fromarray(image).save(out/(key+'.png'));print('CAPTURE',key,image.mean(),flush=True)
 keys={f['name']:f for f in movie['frames'] if f['name']}
 shot('clean',keys['clean']);shot('repeat',keys['clean'])
 for k in ('airborne','moving','deposited','settled'):shot(k,keys[k])
 # Flush temporal effects after washing using a discarded camera cut.
 apply(keys['washed'])
 pose.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(0,-5,6),Gf.Vec3d(*target),Gf.Vec3d(0,0,1)).GetInverse())
 step(8,3)
 pose.Set(mat);shot('washed',keys['washed'])
 if '--sequence' in sys.argv:
  seq=out/'motion';seq.mkdir()
  if fast:
   from v87.dust import Images
   writer=Images()
  for j,f in enumerate(movie['frames']):
   if Path('runs/usage-hold/PAUSED').exists():raise RuntimeError('usage hold')
   apply(f)
   step(1 if not f['name'] else 6,2)
   if fast:writer.write(ann.get_data()[:,:,:3],seq/f'{j:04d}.jpg')
   else:Image.fromarray(ann.get_data()[:,:,:3]).save(seq/f'{j:04d}.jpg',quality=92)
   if j%50==0:print('MOVIE',j,flush=True)
  if fast:writer.close()
 rockeye=[1.9,1.4,1.65];rocktarget=[3.1,4.1,.3]
 pose.Set(Gf.Matrix4d().SetLookAt(Gf.Vec3d(*rockeye),Gf.Vec3d(*rocktarget),Gf.Vec3d(0,0,1)).GetInverse())
 rocks.GetVisibilityAttr().Set('invisible');shot('sand',keys['settled'])
 rocks.GetVisibilityAttr().Set('inherited');shot('rocks',keys['settled'])
 (out/'capture.json').write_text(json.dumps(dict(eye=eye,target=target,rockeye=rockeye,rocktarget=rocktarget,exposure=exposure,profile=folder.name,counts={k:len(f['air']) for k,f in keys.items()})))
try:main()
except BaseException:
 traceback.print_exc();sys.stderr.flush();os._exit(1)
app.close()
