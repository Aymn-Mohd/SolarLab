from v6.kiss import scans
from kiss_icp.kiss_icp import KissICP
from kiss_icp.config import KISSConfig
import numpy as np,json
from pathlib import Path
folder=Path('data/v5/bench/e1b/gazebo/raw-0/100-018')
frames=scans(folder);report=[]
for voxel,lo,hi,motion,keep in [(.2,0.,35.,.1,'all'),(.1,0.,35.,.1,'all'),(.4,0.,35.,.1,'all'),(.2,2.5,15.,.1,'all'),(.2,0.,35.,.01,'all'),(.2,0.,35.,.1,'posts')]:
 c=KISSConfig();c.data.deskew=False;c.data.max_range=hi;c.data.min_range=lo;c.mapping.voxel_size=voxel;c.adaptive_threshold.min_motion_th=motion;c.registration.max_num_threads=1
 k=KissICP(c)
 for f in frames:
  if keep=='posts':f=f[(f[:,2]>-.55)&(f[:,2]<-.14)]
  k.register_frame(f[:,:3].astype(float),np.zeros(len(f)))
 report.append(dict(voxel=voxel,min_range=lo,max_range=hi,min_motion=motion,keep=keep,x_m=float(k.last_pose[0,3])))
print(report)
Path('data/v6/ablation.json').write_text(json.dumps(report))
