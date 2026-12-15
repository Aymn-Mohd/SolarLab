from pathlib import Path
import json,shutil,cv2,numpy as np
r=Path('releases/v0.8.6-dev');d=Path('data/v86')
metrics={}
def read(path):return json.loads(path.read_text())
for terrain in ['flat','rolling']:
 for key in ['rover','ground','overview']:
  images=[]
  for mode in ['plain','textured']:
   label=f'{terrain}-{mode}'
   src=d/label/(key+'.png')
   shutil.copy(src,r/(label+'-'+key+'.png'))
   images.append(cv2.imread(str(src)))
  diff=float(cv2.absdiff(*images).mean());assert diff>2
  metrics[terrain+'-'+key]=diff
table=[]
for seed in (100,101):
 for mode in ['plain','textured']:
  name=f'turn-{seed}-{mode}';f=d/name
  run=read(f/'done.json');score,=read(f/'scores.json')
  assert run['n']==641 and score['view']=='nav' and score['mode']=='rgbd'
  if mode=='plain':base=read(f/'frames.json')
  else:assert base==read(f/'frames.json')
  peak=max(int(s.split(',')[1]) for s in Path(f'runs/v86/{name}.csv').read_text().splitlines())
  table.append([seed,mode,round(100*score['tracked'],2),score['valid'],round(run['wall_s']*1000/641,2),peak])
  metrics[name]=dict(score=score,run=run,peak_mib=peak)
print(table);(r/'metrics.json').write_text(json.dumps(metrics,indent=2))
(r/'README.md').write_text(Path('v86/GUIDE.md').read_text()+'\n|Seed|Ground|Tracked %|Strict pass|ms / paired timestamp|Peak MiB|\n|---|---|---:|---|---:|---:|\n'+''.join('|'+'|'.join(map(str,row))+'|\n' for row in table))
