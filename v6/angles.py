"""Angle between actual outgoing mirror ray and ray to the observing camera for each visible panel pixel."""
import json,numpy as np,re
from pathlib import Path
results=[]
for profile in ['compact','native']:
 for seed in [100,101]:
  for i in range(12):
   folder=Path(f'data/v5/rtx/{profile}/{seed}-{i:02}')
   a=json.loads((folder/'snapshot.json').read_text())
   sun=a['states'][0]
   el,az=np.deg2rad([sun['elevation'],sun['azimuth']])
   S=np.array([np.sin(az)*np.cos(el),np.cos(az)*np.cos(el),np.sin(el)])
   camera=a['camera'];pitch=np.deg2rad(camera['pitch'])
   for j,pose in enumerate(a['poses']):
    mask=np.load(folder/f'{j:04}.mask.npy')
    h,w=mask.shape;ids=json.loads((folder/f'{j:04}.json').read_text())['ids']
    lut=np.zeros((int(mask.max())+1,3))
    for k,path in ids.items():
     m=re.search(r'/(r\d+_p\d+)/glass',str(path))
     if not m or not 0<=int(k)<len(lut):continue
     yaw,t=np.deg2rad(a['panels'][m[1]][3:])
     n=np.array([np.sin(t)*np.sin(yaw),-np.sin(t)*np.cos(yaw),np.cos(t)])
     if n@S>0:lut[int(k)]=2*(n@S)*n-S
    v,u=np.where(np.any(lut,axis=1)[mask])
    best=None
    if len(v):
     dz=(h/2-v-.5)/(w/2)
     R=np.array([(u+.5-w/2)/(w/2),np.cos(pitch)-dz*np.sin(pitch),np.sin(pitch)+dz*np.cos(pitch)]).T
     best=float(np.rad2deg(np.arccos(np.clip(np.max(-np.sum(R*lut[mask[v,u]],axis=1)/np.linalg.norm(R,axis=1)),-1,1))))
    results.append(dict(profile=profile,seed=seed,case=i,frame=j,azimuth=sun['azimuth'],elevation=sun['elevation'],min_glass_angle_deg=best))
print('visible',sum(x['min_glass_angle_deg'] is not None for x in results),len(results))
Path('data/v6/angles.json').write_text(json.dumps(results))
