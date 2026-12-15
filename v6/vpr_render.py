import json,shutil
from pathlib import Path
root=Path('data/v6/vpr').resolve()
root.mkdir(exist_ok=True,parents=True)
assert shutil.disk_usage(root).free>20*2**30
for seed in [100,101]:
 for pitch in [5,6,7,8,10]:
  for landmark in [0,1]:
   d=root/f'{seed}-{pitch}-{landmark}'
   if (d/'render.json').exists():continue
   d.mkdir(exist_ok=True)
   a=json.loads(Path(f'data/v5/rtx/compact/{seed}-00/snapshot.json').read_text())
   for k,p in a['panels'].items():p[1]+=int(k[1:4])*(pitch-6)
   a.update(case=dict(pitch=pitch,landmarks=landmark,seed=seed),poses=[])
   for q in [0,1]:
    for k in range(5):
     for j in range(28):a['poses'].append([j*.5,(k+.5)*pitch+q*.25,0,k,1.25*len(a['poses'])])
   (d/'snapshot.json').write_text(json.dumps(a))
   print(d)
