"""Interleave saved and current detectors on identical raw arrays in a private cwd."""
import json,os,time,tempfile,importlib.util
from pathlib import Path
root=Path.cwd()
work=Path(tempfile.mkdtemp(dir=root/'data/v87'))
os.chdir(work)
def load(path):
 # The frozen script starts generation at module scope. Import its pure functions only.
 target=work/(path.parent.parent.name+'_'+str(len(list(work.glob('*.py'))))+'.py')
 target.write_text(path.read_text().split('timing=[[],[]]')[0])
 spec=importlib.util.spec_from_file_location(target.stem,target)
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 return mod
old=load(root/'data/v87/baseline/v85/thermal.py')
new=load(root/'v85/thermal.py')
records=json.loads((root/'data/v85/ir/results.json').read_text())
elapsed=[0.,0.]
for i,row in enumerate(records):
 if (root/'runs/usage-hold/PAUSED').exists():raise SystemExit(75)
 img,_=old.scene(*(row[k] for k in ('seed','height','poa','delta','sigma')))
 for k in (i%2,1-i%2):
  ctx={}
  start=time.perf_counter()
  if k:
   boxes=new.paired(img,ctx);local=new.local(img,boxes,ctx)
  else:
   boxes=old.paired(img);local=old.local(img,boxes)
   reference=local
  elapsed[k]+=time.perf_counter()-start
  assert boxes==row['boxes']
  assert sorted(set(b[0] for b in local))==row['contrast']
  if k:current=local
 assert current==reference
print(len(records),'cases, exact boxes including local',elapsed)
