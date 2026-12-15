import cv2,json,numpy as np
from twin.sensors import sense
from twin.terrain import height
from pathlib import Path
p=Path('data/v6/paired')
summary=json.loads((p/'summary.json').read_text())
acc={}
for name in summary:
 s=json.loads((p/(name+'.json')).read_text())
 r=s['s']['rover'];c=s['c'];l=s['layout']
 args=(s['s'],c,l,100,{})
 a,points,scan,obs=sense(*args)
 b,other,*_=sense(*args)
 assert np.array_equal(other,points) and all(np.array_equal(a[k],b[k]) for k in a)
 if name=='uneven':
  assert max(abs(z-height(c,x,y)) for x,y,z in r['wheels'])<1e-9
  assert max(abs(v['base']-height(c,v['x'],v['y'])) for v in l['panels'])<1e-9
  assert min(v['z']-v['base'] for v in l['panels'])>1
  assert np.allclose(np.linalg.norm(obs['imu'][:3]),9.81,atol=.04)
  assert abs(np.linalg.norm(points[:,:3],axis=1).mean()-acc['dry'][1])>.001
  assert np.count_nonzero(a['depth']!=acc['dry'][0]['depth'])>100
 for k,img in a.items():cv2.imwrite(str(p/(name+'-'+k+'.png')),img[:,:,::-1] if k=='rgb' else img)
 acc[name]=a,float(np.linalg.norm(points[:,:3],axis=1).mean())
for name,(a,dist) in acc.items():
 row=summary[name]
 row['mean_lidar_range']=dist
 for k in ['rgb','depth','thermal']:
  row[k+'_mae']=float(np.abs(a[k].astype(float)-acc['dry'][0][k]).mean())/(100 if k=='thermal' else 5000 if k=='depth' else 1)
 if name not in ['dry','hot','cold']:assert row['rgb_mae']>0,name
 if name in ['heavy','hot','cold','cloud','light']:assert row['thermal_mae']>0
 print(name,round(row['rgb_mae'],3),round(row['thermal_mae'],3),round(row['depth_mae'],3))
(p/'checked.json').write_text(json.dumps(summary))
