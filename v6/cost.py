from pathlib import Path
from collections import Counter
import json,sys,re
d=Path(sys.argv[1]);m=json.loads((d/'manifest.json').read_text())
periods={('/solarlab/'+k if not k.startswith('/') else k):round(1e9/v['hz']) for k,v in m['streams'].items()}
n=Counter();prev={};gaps=Counter();jitter=Counter();wall=[];steps=[]
for ch in sorted(d.glob('chunk-*')):
 for line in (ch/'frames.jsonl').open():
  r=json.loads(line)
  if 'wall_ns' in r:
   if wall:steps.append((r['wall_ns']-wall[-1])/1e6)
   wall.append(r['wall_ns'])
  for k in r['cdr']:
   t=r['sim_ns']
   if k in prev:
    delta=t-prev[k]
    slots=round(delta/periods[k])
    if slots!=1:gaps[k]+=abs(slots-1)
    jitter[k]=max(jitter[k],abs(delta-periods[k]))
   n[k]+=1;prev[k]=t
print("max period error ns",max(jitter.values()))
if "--strict" in sys.argv:assert max(jitter.values())==0
assert not gaps and all(n[k]==1+round(m['seconds']*1e9)//p for k,p in periods.items())
import numpy as np
if '--strict' in sys.argv:sys.exit(0)
timefile=Path('runs/v3/hour.time').read_text()
cpu=sum(float(x) for x in re.findall(r'(?:User|System) time \(seconds\): ([.\d]+)',timefile))
v=dict(period_error_ns=jitter,frames=m['frames'],counts=n,gaps=gaps,interval_ms_p50_p95_max=np.percentile(steps,[50,95,100]).tolist(),cpu_s=cpu,wall_s=m['wall_s'],effective_speed=m['effective_speed'],bytes=m['bytes'],peak_kib=m['peak_kib'],day_gib=m['bytes']*24/2**30,day_wall_hours=m['wall_s']*24/3600,day_cpu_hours=cpu*24/3600)
print(v);Path('data/v6/cost.json').write_text(json.dumps(v))
