"""Short range analytic profile. Oriented box ray tests, finite sampled terrain."""
from v8.rays import obb_interval
import numpy as np,cv2,math
from .poses import rot
cv2.setNumThreads(1)
LIMIT=6.
def normal(obj):
 if "rotation" in obj:return np.asarray(obj["rotation"],float)
 return rot('z',np.deg2rad(obj.get('yaw_deg',0)))@rot('x',np.deg2rad(obj.get('tilt_deg',0)))
def boxes(mask,kind):
 out=[]
 for i in np.unique(mask):
  if i==0:continue
  y,x=np.where(mask==i)
  out.append(dict(instance=int(i),semantic=int(kind[i]),xywh=list(map(int,cv2.boundingRect(np.stack([x,y],1).astype('i')))),pixels=len(x)))
 return out
class Sensors:
 def __init__(self,farm,seed,w=160,camera_range=LIMIT):
  self.camera_range=camera_range
  self.height=farm.height
  self.w=w;self.h=w*3//4;self.seed=seed
  self.parts={p['id']:[dict(id=p['id']+'_'+s['edge'],kind='support',center=[*s['xy'],s['ground_z']+s['length']/2],size=[.07,.07,s['length']]) for s in p.get('supports',[])] for p in farm.catalogue}
  items=sorted(farm.catalogue+[v for a in self.parts.values() for v in a],key=lambda p:p['id'])
  self.ids={p['id']:i+1 for i,p in enumerate(items)}
  assert len(self.ids)==len(items)<65535
  self.classes={k:i+1 for i,k in enumerate(sorted({p['kind'] for p in items}))}
  self.kind=np.array([0]+[self.classes[p['kind']] for p in items],'u1')
  self.items=[None]+items
  self.objs={p['id']:(np.array(p['center']),np.maximum(np.array(p['size'])/2,.005),normal(p)) for p in items}
  y,x=np.indices((self.h,w))
  self.camera=np.stack([(x+.5-w/2)*2/w,(y+.5-self.h/2)*2/w,np.ones_like(x)],-1).reshape(-1,3)
  a,b=np.meshgrid(np.deg2rad(np.arange(360)),np.deg2rad([0,-10,-22,8,18]))
  self.lidar=np.stack([np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),np.sin(b)],-1).reshape(-1,3)
  self.extent=np.max(abs(self.camera[:,:2]/self.camera[:,2:]),axis=0)
  X,Y=np.meshgrid(np.arange(-10,25.25,.25),np.arange(-6,17.25,.25))
  self.ht=np.broadcast_to(farm.height(X,Y),X.shape).astype("f")
 def ground(self,p):
  x=(p[:,0]+10)*4;y=(p[:,1]+6)*4
  a=x.astype(int).clip(0,self.ht.shape[1]-2);b=y.astype(int).clip(0,self.ht.shape[0]-2)
  u=(x-a).clip(0,1);v=(y-b).clip(0,1)
  z=(1-v)*((1-u)*self.ht[b,a]+u*self.ht[b,a+1])+v*((1-u)*self.ht[b+1,a]+u*self.ht[b+1,a+1])
  outside=(x<0)|(y<0)|(x>self.ht.shape[1]-1)|(y>self.ht.shape[0]-1)
  if outside.any():z[outside]=self.height(p[outside,0],p[outside,1])
  return z
 def cast(self,A,dirs,near):
  o=A[:3,3];D=dirs@A[:3,:3].T
  norm=np.linalg.norm(D,axis=1);norm2=norm**2;limit=(self.camera_range if dirs is self.camera else LIMIT)/norm
  dist=limit.copy();mask=np.zeros(len(D),'uint16')
  for i in range(3):
   if i==0:p=o[None]
   else:p=o+D*dist[:,None]
   g=(self.ground(p)-o[2])/np.minimum(D[:,2],-1e-6)
   dist=np.where((g>.02)&(g<limit),g,limit)
  for k in near:
   c,b,R=self.objs[k];delta=c-o
   # Reject rays outside the enclosing sphere before testing box slabs.
   radius=b@b
   if dirs is self.camera:
    z=delta@A[:3,2];r=np.sqrt(radius)
    if z+r<0 or z-r>self.camera_range:continue
    if any(abs(delta@A[:3,j])>max(0,z+r)*self.extent[j]+r for j in (0,1)):continue
   t=D@delta
   ix=np.flatnonzero((t>0)&(t*t>=(delta@delta-radius)*norm2))
   if not len(ix):continue
   q=delta@R;u=D[ix]@R
   entry,exit=obb_interval(q,u,b)
   keep=(entry>.03)&(entry<dist[ix])&(entry<exit)
   mask[ix[keep]]=self.ids[k];dist[ix[keep]]=entry[keep]
  dist[dist>=limit]=0
  return dist,mask
 def read(self,m,loaded,ns,plant,inspection_thermal_only=False):
  sr=plant['sr']
  near=sorted(p['id'] for p in loaded if sum((x-y)**2 for x,y in zip(p['center'][:2],m['base'][:2,3]))<(max(LIMIT,self.camera_range)+max(p["size"])+1)**2)
  near=sorted(near+[v['id'] for k in near for v in self.parts[k]])
  def rng(channel):return np.random.default_rng([self.seed,int(ns),channel])
  B=m['base'];L=B.copy();L[:3,3]+=B[:3,2]*.65
  di,idx=self.cast(L,self.lidar,near)
  self.lidar_instances=idx[di>0].copy()
  good=di>0;di[good]+=rng(1).normal(0,.004,good.sum())
  points=np.column_stack([self.lidar[good]*di[good,None],np.full(good.sum(),.5)]).astype('<f4')
  sun=np.array([plant['sun'][k] for k in ['east','north','up']]);sun/=np.linalg.norm(sun)
  views={};summary={}
  for cam in ('nav','inspection','side'):
   A=m[cam];depth,mask=self.cast(A,self.camera,near)
   ok=depth>0;rgb=np.full((len(depth),3),[120,172,210],'u1');rgb[ok]=[195,159,108]
   temp=np.full(len(depth),30.) if cam=="inspection" or not inspection_thermal_only else None
   best=181.
   for i in np.unique(mask):
    if i==0:continue
    ix=np.flatnonzero(mask==i);p=self.items[i]
    if p['kind']=='crop':
     rgb[ix]=p.get('rgb8',[87,145,46])
     if temp is not None:temp[ix]=plant.get('canopy_temp',27.)
     continue
    if p['kind']!='panel':
     rgb[ix]=[141,139,132];continue
    loss=1-plant.get('transmission',{}).get(p['id'],sr[p['row']]);c,b,R=self.objs[p['id']]
    q=self.camera[ix]@A[:3,:3].T
    local=(A[:3,3]+depth[ix,None]*q-c)@R
    cell=(np.abs((local[:,:2]+b[:2])%.19-.095)>.088).any(1)
    rgb[ix]=np.array([28,53,86])+cell[:,None]*60+loss*np.array([180,110,60])
    if temp is not None:temp[ix]=plant.get('module_c',{}).get(p['id'],plant['temp']+4*loss)
    n=R[:,2]
    if n@sun>0:
     v=sun-2*(n@sun)*n
     best=min(best,np.rad2deg(np.arccos(np.clip((q@v/np.linalg.norm(q,axis=1)).max(),-1,1))))
   shape=(self.h,self.w)
   mask=mask.reshape(shape)
   z=np.where(ok,np.maximum(.001,depth+rng(10+len(views)).normal(0,.001,len(depth))),0)
   channel=len(views)
   views[cam]=dict(rgb=rgb.reshape(*shape,3),depth=np.rint(z.reshape(shape)*5000).astype('<u2'),instance=mask,semantic=self.kind[mask])
   if temp is not None:views[cam]["thermal"]=np.rint(100*(273.15+temp.reshape(shape)+rng(20+channel).normal(0,.05,shape))).astype('<u2')
   summary[cam]=dict(boxes=boxes(mask,self.kind),specular_deg=float(best) if best<=180 else None)
  return views,points,np.where(di[:360]>0,di[:360],np.inf).astype('f'),summary
