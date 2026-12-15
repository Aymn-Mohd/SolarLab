"""Assemble verified private dev results without modifying the run trees."""
from pathlib import Path
from shutil import copy2
import json,hashlib,sys,subprocess
base,results,web,dest=map(Path,sys.argv[1:])
dest.mkdir(parents=True,exist_ok=False)
load=lambda f:json.loads(f.read_text())
table=['# Park pilots · SolarLab 0.8.8-dev','', 'Fixed forward camera, kinematic 0.4 m/s. Each gallery is paired with a lateral 0.24 m offset along the same lane. Exact nearest gallery index counts as a hit. Reported tracking uses all timestamps, even when trajectory validity fails. These are developer checks only.','', '| Park | Seed | RGB-D frames | Tracked | Resets | Maps | Valid | BoQ correct | GPU peak MiB | Crop pixels | Crop returns |','|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|']
for p in ['dubai','tracker','europe','agrisolar']:
 for seed in [100,101]:
  key=f'{p}-{seed}-mature';s=base/key;d=results/key
  z=dest/key;z.mkdir()
  a=load(d/'audit.json')
  assert a['seed']==seed and a['preset']==p and a['layout']==hashlib.sha256((s/'layout.json').read_bytes()).hexdigest()
  assert a['frames']>=201 and a['boq']['queries']>=9
  if p=='agrisolar':assert min(a['crop_pixels'],a['crop_returns'])>0
  b=a['boq'];r=a['orb']
  table.append(f"|{p}|{seed}|{a['frames']}|{r['tracked']:.1%}|{r['resets']}|{r['maps']}|{r['valid']}|{b['correct']}/{b['queries']}|{a['device_peak_mib']}|{a['crop_pixels']}|{a['crop_returns']}|")
  for f in ('ground.png','rover.png','overview.png','audit.json','done.json','scores.json','boq.json'):copy2(d/f,z)
  if seed==100:copy2(d/'drive.mp4',z)
  for f in ('layout.json','weather.json','sky.json','sensors/summary.json','sensors/000.npz'):copy2(s/f,z)
for s in base.glob('agrisolar-*'):
 if s.name.endswith('-mature'):continue
 z=dest/s.name;z.mkdir()
 for f in ('layout.json','weather.json','sky.json','sensors/summary.json','sensors/000.npz'):copy2(s/f,z)
copy2('data/v88/matrix.json',dest)
for name in ('PRESETS.md','MATERIALS.md','GUIDE.md'):copy2(Path('v88')/name,dest)
copy2(web/'SolarLab-Parks-Studio.html',dest)
(dest/'RESULTS.md').write_text('\n'.join(table)+'\n')
(dest/'COMMIT').write_bytes(subprocess.check_output(['git','rev-parse','HEAD']))
subprocess.run(['git','archive','--format=tar.gz','-o',str(dest/'source.tar.gz'),'HEAD','v88','v86','studio','twin','v8','v85','v6','configs','assets','docs/licences.md'],check=True)
files=sorted(f for f in dest.rglob('*') if f.is_file())
(dest/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+str(f.relative_to(dest))+'\n' for f in files))
print(len(files),sum(f.stat().st_size for f in files))
