"""Precompute mirror directions over actual glass. Verify again on rasterised visible glass."""
from pathlib import Path
import math,numpy as np,json
D=Path('data/v7')
def route():
 a=json.load(open('data/v6/paired/live/snapshot.json'))['route']
 a[0]=[1.,3.]
 poses=[]
 for (x,y),(u,v) in zip(a,a[1:]):
  length=math.hypot(u-x,v-y)
  n=round(length*50)
  for step in range(n):
   f=step/n
   X=x+f*(u-x);Y=y+f*(v-y)
   k=int(Y//6) if y==v and 0<=X<=13.828 else -1
   poses.append([X,Y,math.degrees(math.atan2(v-y,u-x)),k,len(poses)/20])
 poses.append([*a[-1],0,-1,len(poses)/20])
 return poses
def vectors(a):
 p=np.array(list(a['panels'].values()))
 yaw,t=np.deg2rad(p[:,3:].T)
 n=np.array([np.sin(yaw)*np.sin(t),-np.cos(yaw)*np.sin(t),np.cos(t)]).T
 u=np.stack([np.cos(yaw),np.sin(yaw),np.zeros_like(t)],1)
 v=np.cross(n,u)
 return p[:,:3],n,u,v
def solve(a):
 p,n,u,v=vectors(a)
 pitch=np.deg2rad(20)
 points=p[:,None,:]+.017*n[:,None,:]+np.linspace(-.545,.545,5)[None,:,None]*u[:,None,:]
 rays=[]
 for f in np.linspace(-1.117,1.117,21):
  P=points+f*v[:,None,:]
  for x in np.arange(.1,13.83,.2):
   r=P-[x,3,.6]
   h=r[:,:,1]*np.cos(pitch)+r[:,:,2]*np.sin(pitch)
   valid=(np.abs(r[:,:,0])<h)&(abs(-r[:,:,1]*np.sin(pitch)+r[:,:,2]*np.cos(pitch))<.75*h)&(P[:,:,1]<8)
   q=-r/np.linalg.norm(r,axis=2,keepdims=True)
   m=(q*n[:,None,:]).sum(2)
   rays.extend((2*m[:,:,None]*n[:,None,:]-q)[valid&(m>0)])
 rays=np.array(rays);az=np.rad2deg(np.arctan2(rays[:,0],rays[:,1]));el=np.rad2deg(np.arcsin(rays[:,2]))
 result={}
 for e in (15,35,55,75):
  ok=(az>=0)&(az<90)
  fit=np.where(ok,abs(el-e),999).argmin()
  result[e]=dict(az=float(az[fit]),miss=float(abs(el[fit]-e)),reachable=bool(abs(el[fit]-e)<=2))
 return result
if __name__=='__main__':
 for seed in [100,101]:
  a=json.load(open(f'data/v5/rtx/compact/{seed}-00/snapshot.json'))
  sol=solve(a);print(seed,sol)
  (D/f'az-{seed}.json').write_text(json.dumps(sol))
 (D/'poses.json').write_text(json.dumps(route()))
 print(len(route()))
