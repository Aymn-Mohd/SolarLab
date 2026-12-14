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
