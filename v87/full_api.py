"""Compare the original three thermal channels and every label at fixed camera poses."""
import importlib.util,json,time,os
from pathlib import Path
import numpy as np
from v8.sensors import Sensors
from v8.poses import route,Rig,basepose
from v8.farm import Farm
spec=importlib.util.spec_from_file_location('v8.reference_sensors',Path('data/v87/baseline/v8/sensors.py'))
baseline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
times=[0.,0.];n=0
for seed in (100,101):
 for terrain in ('flat','rolling'):
  d=Path(f'data/v8/stream-{seed}-5-{terrain}')
  load=lambda key:json.loads((d/(key+'.json')).read_text())
  farm=Farm(load('run')['config'])
  plant,history=load('plant'),load('history')
  a,b=baseline.Sensors(farm,seed),Sensors(farm,seed)
  assert np.array_equal(a.ht,b.ht)
  rig=Rig(160,120)
  for i,(_,x,y,yaw,_) in enumerate(route(1)):
   if i>=len(history):break
   if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
   pose=rig.measure(basepose(x,y,yaw,farm),yaw)
   args=pose,farm.catalogue,history[i]['ns'],plant[i]
   out=[None,None]
   for j in (i%2,1-i%2):
    start=time.perf_counter()
    out[j]=(a,b)[j].read(*args)
    times[j]+=time.perf_counter()-start
   old,new=out
   assert old[3]==new[3]
   for key in (1,2):assert np.array_equal(old[key],new[key])
   for cam in ('nav','inspection','side'):
    assert old[0][cam].keys()==new[0][cam].keys()
    for key,arr in old[0][cam].items():
     assert np.array_equal(arr,new[0][cam][key]),(seed,terrain,i,cam,key)
   n+=1
  print(seed,terrain,n,times,flush=True)
assert n==480
