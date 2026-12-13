from solar.io import *
import tarfile,shutil,subprocess,os,tempfile
R=Path('runs/v3');D=Path('data/v3');home=D/'SolarLab-0.3'
label=sys.argv[1]
if label not in ['core','full']:raise ValueError(label)
release=ROOT/'releases'/label;release.mkdir(exist_ok=True,parents=True)
work=Path(tempfile.mkdtemp(dir=R,prefix='pack-'))
def copy(p,d):
    d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,d)
def linkdir(src,dst):
    shutil.copytree(src,dst,copy_function=os.link)
def seal(p):
    files=sorted(x for x in p.rglob('*') if x.is_file() and x!=p/'manifest.sha256')
    (p/'manifest.sha256').write_text(''.join(digest(x)+'  '+str(x.relative_to(p))+'\n' for x in files))
    subprocess.run(['sha256sum','--quiet','-c','manifest.sha256'],cwd=p,check=True)
    print('verified',p,len(files),flush=True)
def pack(src,name):
    dest=release/name
    tmp=dest.with_suffix('.tmp')
    with tarfile.open(tmp,'w:gz' if name.endswith('.gz') else 'w') as f:f.add(src,arcname=src.name)
    subprocess.run(['tar','tf',str(tmp)],stdout=subprocess.DEVNULL,check=True)
    tmp.replace(dest)
    print(name,dest.stat().st_size,flush=True)
if label=='full':
    subprocess.run(['.train/bin/python','v3/portable.py'],check=True)
bundle=work/'SolarLab-0.3-software'
for file in subprocess.check_output(['git','ls-files'],text=True).splitlines():
    p=Path(file)
    if p.suffix in ['.py','.sh','.toml','.txt','.yaml','.js','.json','.npz','.sha256'] or file.startswith('v3/'):copy(p,bundle/p)
for src in ['README.md','HARDWARE.md','DATA_CARD.md','PROTOCOL.md','DECISIONS.md','POSTFREEZE.md']:copy(Path('v3')/src,bundle/src)
linkdir(R/'bundle/wheels',bundle/'wheels')
for p in [Path('runs/v1/replay.html'),Path('runs/v1/comparison.png'),R/'report.md']:copy(p,bundle/p.name)
if label=='full':
    copy(R/'grid-portable.npz',bundle/'runs/v3/grid-portable.npz')
for p in R.iterdir():
    if p.is_file() and p.suffix in ['.pt','.csv','.json','.md','.freeze','.log','.exit'] and p.name not in ['finalize.log','finalize.exit','core.log','core.exit']:copy(p,bundle/p)
for p in ['versions.json','camera.json','sweep.json','visual.json','splits.json','metrics.json','config.yaml','sequences.csv','power.freeze','decisions.md']:
    copy(Path('runs/v1')/p,bundle/'runs/v1'/p)
for p in ['example','hardware','recal']:linkdir(D/p,bundle/'sample'/p)
copy(D/'fixture_comparison/ranking.csv',bundle/'sample/fixture_ranking.csv')
copy(Path('runs/v1/first/sheet.png'),bundle/'sample/first-sheet.png')
linkdir(Path('runs/v1/first/crops'),bundle/'sample/first/crops')
copy(Path('data/v1/100/dry/none-45-12/sheet.png'),bundle/'sample/12-overlays.png')
write(bundle/'build.json',dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),release=label,host=platform.node(),code='0.3.0'))
seal(bundle);pack(bundle,'SolarLab-0.3-software.tar.gz')
data=work/'SolarLab-0.3'
for dir in ['power','control']:linkdir(home/dir,data/dir)
for f in ['audit.json','sequences.csv','splits.csv']:copy(home/f,data/f)
for rel in pd.read_csv(data/'sequences.csv').sequence:
    name=rel.replace('/','_');linkdir(home/'images'/name,data/'images'/name)
for f in [D/'policies.parquet',D/'sensitivity.parquet',D/'heldout.parquet',D/'cal.parquet',D/'fusion.parquet',R/'policy_means.csv',R/'paired.csv',R/'gates.json',R/'heldout.json',R/'fusion_eval.json',R/'secondary.json',R/'summary.json',Path('v3/PROTOCOL.md'),Path('v3/POSTFREEZE.md')]:copy(f,data/'study'/f.name)
if label=='full':
    for f in [D/'grid.parquet',R/'grid.csv',R/'grid-cal.json']:copy(f,data/'study'/f.name)
for f in [Path('v3/DATA_CARD.md'),R/'report.md',Path('v3/baseline.py'),Path('runs/v1/camera.json')]:copy(f,data/f.name)
linkdir(D/'ros',data/'ros')
if label=='full':copy(D/'native-example.zip',data/'native-example.zip')
seal(data)
pack(data,'SolarLab-0.3-dataset.tar')
archives=sorted(release.glob('*.tar*'))
(release/'SHA256SUMS').write_text(''.join(digest(p)+'  '+p.name+'\n' for p in archives))
subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=release,check=True)
write(release/'evidence.json',dict(verified=True,workspace=str(work.resolve()),files=[p.name for p in archives]))
