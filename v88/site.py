"""Shared route and terrain for the four experimental parks."""
import numpy as np,json,hashlib
from pathlib import Path
from v8.farm.terrain import Terrain
from v8.poses import basepose
class Site:
 def __init__(self,root):
  self.root=Path(root)
  raw=(self.root/'layout.json').read_bytes()
  self.layout=L=json.loads(raw)
  self.hash=hashlib.sha256(raw).hexdigest()
  self.seed=L['seed'];assert self.seed in range(100,110)
  self.catalogue=L['catalogue'];self.preset=L['preset']
  c=L['farm_config']
  self.ground=Terrain(L['terrain'],self.seed,c.get('pitch',6),**c.get('terrain_params',{}))
  if L.get('meta',{}).get('use_height_atlas') and (self.root/'atlas/height.npy').is_file():
   from scipy import ndimage as _nd
   _zg=np.load(self.root/'atlas/height.npy');_b=json.loads((self.root/'atlas/bounds.json').read_text())
   def _h(x,y,_zg=_zg,_b=_b):
    xa,ya=np.asarray(x,float),np.asarray(y,float);hh,ww=_zg.shape
    u=np.clip((xa-_b[0])/(_b[2]-_b[0]),0.,1.)*(ww-1);v=np.clip((ya-_b[1])/(_b[3]-_b[1]),0.,1.)*(hh-1)
    z=_nd.map_coordinates(_zg,[v.ravel(),u.ravel()],order=1,mode='nearest').reshape(xa.shape)
    return float(z) if np.ndim(x)==0 else z
   self.height=_h
   self.normal=lambda x,y,h=.3:[-(_h(x+h,y)-_h(x-h,y))/(2*h),-(_h(x,y+h)-_h(x,y-h))/(2*h),1.]
  else:
   self.height=self.ground.height;self.normal=self.ground.normal
  a,b=np.asarray(L['route'][:2],float)[:,:2]
  if 'meta' in L:
   meta=L['meta'];ang=np.deg2rad(meta['frame_yaw_deg'])
   R=np.array([[np.cos(ang),-np.sin(ang)],[np.sin(ang),np.cos(ang)]])
   start,end=meta['route_local_waypoints'][1:3]
   a,b=R@[1.,start[1]],R@[end[0]-2.,end[1]]
   assert np.min(np.linalg.norm(np.array(L['route'])[:,:2]-a,axis=1))<.55
  self.start=a;self.length=np.linalg.norm(b-a);assert self.length>=8
  self.direction=(b-a)/self.length;self.yaw=np.arctan2(*self.direction[::-1])
  self.weather=json.loads((self.root/'weather.json').read_text())
  assert self.weather['layout']==self.hash
 def pose(self,d,offset=0.):
  assert 0<=d<=self.length
  xy=self.start+self.direction*d+np.array([-self.direction[1],self.direction[0]])*offset
  return basepose(*xy,self.yaw,self)
