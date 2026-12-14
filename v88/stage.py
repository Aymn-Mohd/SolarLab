"""Private USD stage. Procedural plant prototypes and metric terrain, no simulation imports."""
from .site import Site
from v86.ground import bind
from pathlib import Path
from pxr import UsdShade as S,Usd,UsdGeom as U,UsdLux as L,Gf,Sdf
import numpy as np,sys,json,math,cv2
from scipy.spatial.transform import Rotation
def make(site,out,state='dusty'):
 if out.exists():raise FileExistsError(out)
 s=Usd.Stage.CreateNew(str(out.resolve()))
 U.SetStageMetersPerUnit(s,1);U.SetStageUpAxis(s,U.Tokens.z)
 s.SetDefaultPrim(U.Xform.Define(s,'/World').GetPrim())
 tex=site.root/'atlas';bounds=json.loads((tex/'bounds.json').read_text())
 x0,y0,x1,y1=bounds
 x,y=np.meshgrid(np.linspace(x0,x1,math.ceil((x1-x0)*4)+1),np.linspace(y0,y1,math.ceil((y1-y0)*4)+1))
 h,w=x.shape;g=U.Mesh.Define(s,'/World/Ground')
 g.CreatePointsAttr(np.stack((x,y,site.height(x,y)),-1).reshape(-1,3).astype('f').tolist())
 a=np.arange(w*h).reshape(h,w)[:-1,:-1].ravel()
 g.CreateFaceVertexIndicesAttr(np.stack((a,a+1,a+w+1,a+w),1).ravel().tolist())
 g.CreateFaceVertexCountsAttr([4]*len(a));g.CreateSubdivisionSchemeAttr('none')
 bind(s,site.seed,site.preset,atlas=tex,bounds=bounds)
 # Extend the visual horizon without altering any near-field sensor geometry.
 rgb=cv2.imread(str(tex/'color.jpg'))[:,:,::-1].astype(float)/255
 sides=[(x[0],y[0],rgb[-1]),(x[:,-1],y[:,-1],rgb[::-1,-1]),(x[-1,::-1],y[-1,::-1],rgb[0,::-1]),(x[::-1,0],y[::-1,0],rgb[:,0])]
 for side,(xx,yy,edge) in enumerate(sides):
  ring=U.Mesh.Define(s,'/World/Horizon%d'%side)
  scales=np.r_[np.linspace(1.,1.9,46),2.2,2.6,3.4,5.,9.][:,None]
  X=(x0+x1)/2+(xx-(x0+x1)/2)*scales
  Y=(y0+y1)/2+(yy-(y0+y1)/2)*scales
  pts=np.stack((X,Y,site.height(X,Y)),-1)
  ring.CreatePointsAttr(pts.reshape(-1,3).astype('f').tolist())
  count=len(xx);idx=np.arange(X.size).reshape(X.shape)[:-1,:-1].ravel()
  ring.CreateFaceVertexIndicesAttr(np.stack([idx,idx+count,idx+1+count,idx+1],1).ravel().tolist())
  ring.CreateFaceVertexCountsAttr([4]*len(idx));ring.CreateSubdivisionSchemeAttr('none')
  edge=edge[np.linspace(0,len(edge)-1,count).astype(int)]**2.2
  tint=np.exp(-(scales-1)*60)[...,None]
  colors=tint*edge[None]+(1-tint)*edge.mean(0)
  colors*=1+(.07*np.sin(X*.47+Y*.63)+.045*np.sin(X*3.15-Y*4.4)+.06*np.sin(X*11+Y*2.22))[...,None]
  ring.CreateDisplayColorPrimvar('vertex').Set(colors.reshape(-1,3).astype('f').tolist())
 sun=site.weather['sun'];lighting=site.weather[state]
 light=L.DistantLight.Define(s,'/World/Sun')
 light.CreateIntensityAttr(2200*lighting['direct']/max(sun['dni'],1))
 light.AddRotateXYZOp().Set((90-sun['elevation'],0,180-sun['azimuth']))
 sky=L.DomeLight.Define(s,'/World/Sky')
 sky.CreateIntensityAttr(240 if site.preset!='europe' else 560)
 hdri='data/v88/assets/sky.exr' if site.preset=='europe' else 'assets/diffuse.exr'
 sky.CreateTextureFileAttr(Sdf.AssetPath(str(Path(hdri).resolve())));sky.CreateTextureFormatAttr('latlong')
 def block(path,pos,size,col,angle=(0,0,0),leaf=False):
  if leaf:
   obj=U.Sphere.Define(s,path);obj.CreateRadiusAttr(.5)
  else:
   obj=U.Cube.Define(s,path);obj.CreateSizeAttr(1)
  obj.AddTranslateOp().Set(tuple(map(float,pos)));obj.AddRotateXYZOp().Set(tuple(map(float,angle)))
  obj.AddScaleOp().Set(tuple(map(float,size)));obj.CreateDisplayColorAttr([tuple(map(float,col))])
 metal=(.44,.47,.48)
 colors=dict(irrigation=(.035,.05,.045),gate=(.1,.26,.2),inverter=(.9,.83,.66),cabinet=(.77,.8,.78),combiner=(.91,.86,.74),landmark=(.99,.36,.06))
 mats={}
 def glass(texture,path,w,l,t):
  if texture not in mats:
   image=site.root/'glass'/(texture+'.png')
   raw=np.fromfile(image.with_suffix('.rgba'),dtype='u1').reshape(512,256,4)
   if not image.exists():assert cv2.imwrite(str(image),cv2.cvtColor(raw,cv2.COLOR_RGBA2BGRA))
   T=Sdf.ValueTypeNames
   base='/World/Coating_'+texture
   mat=S.Material.Define(s,base)
   def shader(name,typ):
    a=S.Shader.Define(s,base+'/'+name);a.CreateIdAttr(typ);return a
   uv=shader('uv','UsdPrimvarReader_float2');uv.CreateInput('varname',T.Token).Set('st')
   tex=shader('map','UsdUVTexture');tex.CreateInput('file',T.Asset).Set(Sdf.AssetPath(str(image.resolve())))
   tex.CreateInput('st',T.Float2).ConnectToSource(uv.ConnectableAPI(),'result')
   surf=shader('surface','UsdPreviewSurface')
   surf.CreateInput('diffuseColor',T.Color3f).ConnectToSource(tex.ConnectableAPI(),'rgb')
   surf.CreateInput('roughness',T.Float).Set(.48)
   mat.CreateSurfaceOutput().ConnectToSource(surf.ConnectableAPI(),'surface')
   mats[texture]=mat
  obj=U.Mesh.Define(s,path+'/glass')
  obj.CreatePointsAttr([(u*w,v*l,t/2+.0005) for u,v in ((-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5))])
  obj.CreateFaceVertexCountsAttr([4]);obj.CreateFaceVertexIndicesAttr([0,1,2,3]);obj.CreateSubdivisionSchemeAttr('none')
  U.PrimvarsAPI(obj).CreatePrimvar('st',Sdf.ValueTypeNames.TexCoord2fArray,'vertex').Set([(0,0),(1,0),(1,1),(0,1)])
  S.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(mats[texture])
 panel_i=0;crops=[]
 for i,p in enumerate(site.catalogue):
  k=p['kind']
  if k=='crop':crops.append(p);continue
  if k in ('road','lane'):continue
  path='/World/Part%d'%i;w,l,t=p['size'];tilt=p.get('tilt_deg',0);yaw=p.get('yaw_deg',0)
  parent=U.Xform.Define(s,path);parent.AddTranslateOp().Set(tuple(p['center']));parent.AddRotateXYZOp().Set((tilt,0,yaw))
  parent.GetPrim().SetCustomDataByKey('catalogueID',p['id'])
  if k=='fence':
   along=w>=l;length=max(w,l)
   def axes(a,b,z):return (a,b,z) if along else (b,a,z)
   for j in range(4):block(path+'/rail%d'%j,axes(0,0,t*(j/3-.5)),axes(length,.024,.022),metal)
   for j in range(math.ceil(length/2.5)):
    block(path+'/post%d'%j,axes(-length/2+j*length/math.ceil(length/2.5),0,0),(.064,.064,t),metal)
   continue
  if k!='panel':
   block(path+'/body',(0,0,0),p['size'],colors.get(k,metal))
   if k in ('inverter','cabinet','combiner'):
    for j in range(5):block(path+'/vent%d'%j,(0,-l/2-.005,.1*t+.05*t*j),(.58*w,.01,.018*t),(.09,.11,.12))
   continue
  block(path+'/rim',(0,0,0),(w,l,t),metal)
  key=str(panel_i) if state=='dusty' and p['id'] in site.weather['maps'] else 'clean'
  glass(key,path,w,l,t);panel_i+=1
  for j,f in enumerate(p.get('supports',[])):
   length=f['length']
   block('/World/Post%d_%d'%(i,j),[*f['xy'],f['ground_z']+length/2],(f.get('section_m',.075),f.get('section_m',.075),length),metal)
 if crops:
  pi=U.PointInstancer.Define(s,'/World/Crops')
  species=sorted(set(p.get('crop',p['species']) for p in crops));targets=[]
  for j,name in enumerate(species):
   path='/World/Crops/Type%d'%j;targets.append(Sdf.Path(path));U.Xform.Define(s,path)
   cereal='wheat' in name;vine='vine' in name
   mature=site.layout['stage']=='mature';cut=site.layout['stage']=='harvested'
   col=(.67,.44,.105) if cut or (cereal and mature) else ((.07,.25,.025) if vine else (.23,.50,.055))
   block(path+'/stem',(0,0,0),(.06,.06,1),(.25,.19,.034))
   for m in range(9):
    ang=m*2.4;z=.2 if cereal else .08*math.sin(m)
    block(path+'/leaf%d'%m,(.23*math.cos(ang),.23*math.sin(ang),z),(.15,.15,.65) if cereal else (.54,.34,.58),col,(0,8 if cereal else 37,math.degrees(ang)),True)
  pi.CreatePrototypesRel().SetTargets(targets)
  pi.CreateProtoIndicesAttr([species.index(p.get('crop',p['species'])) for p in crops])
  pi.CreatePositionsAttr([tuple(p['center']) for p in crops]);pi.CreateScalesAttr([tuple(p['size']) for p in crops])
  pi.CreateOrientationsAttr([Gf.Quath(math.cos(math.radians(p.get('yaw_deg',0)/2)),0,0,math.sin(math.radians(p.get('yaw_deg',0)/2))) for p in crops])
 s.GetRootLayer().Save()
 print('STAGE',out,len(site.catalogue),len(crops),flush=True)
if __name__=='__main__':make(Site(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
