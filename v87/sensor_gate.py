import os
import time,numpy as np,json
from pathlib import Path
from v8.sensors import Sensors
from v8.poses import T,Rot
from v8.farm import Farm
def load(p):return json.loads(p.read_text())
seed=int(os.environ.get('DEV_SEED',100))
assert seed in (100,101)
for site in ['flat','rolling']:
 d=Path(f'data/v8/stream-{seed}-5-{site}')
 farm=Farm(load(d/'run.json')['config']);history=load(d/'history.json');plant=load(d/'plant.json')
 start=time.perf_counter();s=Sensors(farm,seed);setup=time.perf_counter()-start
 assert np.array_equal(s.ht,load(d/'ground.json'))
 sec=0
 for i,row in enumerate(history):
  assert not Path('runs/usage-hold/PAUSED').exists()
  m={k:T(Rot.from_quat(a[3:]).as_matrix(),a[:3]) for k,a in row['world'].items()}
  # Recreate exact acquisition transforms rather than a quaternion round trip.
  from v8.poses import route,basepose,Rig
  if not i:seq=route(1);rig=Rig(160,120)
  _,x,y,yaw,_=seq[i];m=rig.measure(basepose(x,y,yaw,farm),yaw)
  t=time.perf_counter();views,lidar,scan,labels=s.read(m,farm.catalogue,row['ns'],plant[i],inspection_thermal_only=True);sec+=time.perf_counter()-t
  arrays={cam+'_'+k:a for cam,v in views.items() for k,a in v.items() if cam=='inspection' or k!='thermal'}
  arrays.update(lidar=lidar,scan=scan)
  with np.load(d/f'{i:05}.npz') as b:
   assert set(b.files)==set(arrays)|{'meta'}
   for k,a in arrays.items():assert np.array_equal(a,b[k]),(site,i,k)
 print(site,setup,sec,len(history),flush=True)
