"""Synthetic short-range sensors. The crop envelope is shared across ray sensors."""
import sys,json,numpy as np
from pathlib import Path
from .site import Site
from v8.sensors import Sensors
from v8.poses import Rig,T0,tum,rot,Rot
site=Site(sys.argv[1]);dst=Path(sys.argv[2]);dst.mkdir(exist_ok=False)
site.catalogue=[p for p in site.catalogue if p['kind'] not in ('road','lane')]
for p in site.catalogue:
 p.setdefault('yaw_deg',0);p.setdefault('tilt_deg',0)
 if p['kind']=='crop' and p.get('crop',p['species'])=='wheat':p['rgb8']=[198,164,64]
s=Sensors(site,site.seed);rig=Rig(160,120)
weather=site.weather['dusty'];rows=sorted(weather['rows'],key=int)
plant=dict(sun=site.weather['sun'],sr={int(k):weather['rows'][k]['sr'] for k in rows},temp=48.,canopy_temp=27.,transmission={k:p['tr'] for k,p in weather['panels'].items()})
cc=s.classes.get('crop',-1);hits=returns=0;history=[]
for i,d in enumerate(np.linspace(.55,7.55,36)):
 if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
 ns=T0+i*500000000;B=site.pose(d);m=rig.measure(B,site.yaw)
 # Look down from the side for the low canopy.
 m['side'][:3,:3]=m['side'][:3,:3]@rot('x',np.deg2rad(-34))
 views,points,scan,labels=s.read(m,site.catalogue,ns,plant)
 arrays={cam+'_'+key:v for cam,img in views.items() for key,v in img.items()}
 for v in views.values():
  mask=v['semantic']==cc;hits+=int(mask.sum())
  if mask.any():
   assert (v['depth'][mask]>0).all() and (v['instance'][mask]>0).all()
   assert abs(float(np.median(v['thermal'][mask]))-30015)<35
 lid=s.lidar_instances;returns+=int((s.kind[lid]==cc).sum())
 assert len(lid)==len(points)
 rng=np.random.default_rng([site.seed,ns,77]);before=site.pose(d-.01);after=site.pose(d+.01)
 R=B[:3,:3];acc=R.T@((after[:3,3]+before[:3,3]-2*B[:3,3])/.025**2+[0,0,9.81])
 rate=Rot.from_matrix(before[:3,:3].T@after[:3,:3]).as_rotvec()/.05
 noisy=dict(imu=np.r_[acc,rate]+rng.normal(0,.002,6),gnss_enu=B[:3,3]+.65*R[:,2]+rng.normal(0,.1,3),wheel_rad=np.full(4,d/.13),row_dc=np.array([weather['rows'][k]['dc'] for k in rows])*(1+rng.normal(0,.003,len(rows))))
 np.savez_compressed(dst/f'{i:03}.npz',**arrays,**noisy,lidar=points,scan=scan,lidar_instance=lid,lidar_semantic=s.kind[lid])
 history.append(dict(ns=ns,poses={k:tum(v) for k,v in m.items()},distance_m=d,wh=(d-.55)*85/.4/3600))
summary=dict(layout=site.hash,preset=site.preset,seed=site.seed,crop_pixels=hits,crop_returns=returns,source='analytic OBB RGB-D and thermal, spinning-ray snapshot, synthetic IMU/GNSS and encoders, kinematic 0.4 m/s',units='depth 1/5000 m, thermal 0.01 K, GNSS ENU m, IMU m/s² rad/s, row_dc W',rows=rows,classes=s.classes,ids=s.ids,history=history)
(dst/'summary.json').write_text(json.dumps(summary))
print(site.preset,hits,returns)
if site.preset=='agrisolar':assert hits and returns
