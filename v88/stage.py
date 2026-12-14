"""Private USD stage. Procedural plant prototypes and metric terrain, no simulation imports."""
from .site import Site
from v86.ground import bind
from pathlib import Path
from pxr import Usd,UsdGeom as U,UsdLux as L,Gf,Sdf
import numpy as np,sys,json,math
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
 crops=[]
 for i,p in enumerate(site.catalogue):
  k=p['kind']
  if k=='crop':crops.append(p);continue
  if k=='road':continue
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
  tr=lighting['panels'][p['id']]['tr'];blue=np.array([.018,.052,.103])+np.array([.62,.41,.17])*(1-tr)
  block(path+'/glass',(0,0,t/2),(w-.032,l-.032,.004),blue)
  for axis,n in enumerate((6,12)):
   for j in range(1,n):
    pos=[0,0,t/2+.0024];pos[axis]=(j/n-.5)*p['size'][axis]
    size=[w-.032,l-.032,.0006];size[axis]=.004
    block(path+'/grid%d_%d'%(axis,j),pos,size,(.29,.36,.42))
  for j,f in enumerate(p.get('supports',[])):
   length=f['length']
   block('/World/Post%d_%d'%(i,j),[*f['xy'],f['ground_z']+length/2],(.075,.075,length),metal)
 if crops:
  pi=U.PointInstancer.Define(s,'/World/Crops')
  species=sorted(set(p['species'] for p in crops));targets=[]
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
  pi.CreateProtoIndicesAttr([species.index(p['species']) for p in crops])
  pi.CreatePositionsAttr([tuple(p['center']) for p in crops]);pi.CreateScalesAttr([tuple(p['size']) for p in crops])
  pi.CreateOrientationsAttr([Gf.Quath(math.cos(math.radians(p.get('yaw_deg',0)/2)),0,0,math.sin(math.radians(p.get('yaw_deg',0)/2))) for p in crops])
 s.GetRootLayer().Save()
 print('STAGE',out,len(site.catalogue),len(crops),flush=True)
if __name__=='__main__':make(Site(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
