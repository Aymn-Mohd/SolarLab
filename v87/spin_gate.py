import time,sys,importlib.util,os
from pathlib import Path
import numpy as np
sys.argv=['spin',os.environ.get('DEV_SEED','100'),os.environ.get('TERRAIN','rolling')]
from twin.bridge import readbag
from rclpy.serialization import serialize_message
spec=importlib.util.spec_from_file_location('testspin',os.environ.get('SPIN','v85/spin.py'))
s=importlib.util.module_from_spec(spec)
start=time.perf_counter();spec.loader.exec_module(s);setup=time.perf_counter()-start
cl=im=0;count=0
for key,msg,ns,_ in readbag(s.folder/'bag'):
 if count%200==0 and Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
 t=(ns-1802678400000000000)/1e9
 if key=='/imu/data':
  a=time.perf_counter();v=s.imu(t);im+=time.perf_counter()-a
  assert v==msg,('imu',t)
 else:
  a=time.perf_counter();v=s.cloud(t);cl+=time.perf_counter()-a
  assert v==msg,('lidar',t)
 count+=1
assert count==6301
print('PASS',count,setup,im,cl)
