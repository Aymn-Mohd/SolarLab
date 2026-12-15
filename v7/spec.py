from plan import *
import subprocess,csv,time
dest=D/'spec'
dest.mkdir(exist_ok=True)
def check(folder):
 cfg=json.loads((folder/'config.json').read_text())
 snap=json.loads((Path('data/v5/rtx')/folder.parent.name/folder.name/'snapshot.json').read_text())
 _,n,_,_=vectors(snap)
 az,e=np.radians([cfg['azimuth'],cfg['elevation']])
 sun=np.array([np.sin(az)*np.cos(e),np.cos(az)*np.cos(e),np.sin(e)])
 m=n@sun
 vec=sun-2*m[:,None]*n
 rows=[]
 for key,q,t in zip(snap['panels'],vec,m):
  if t>0:rows.append(' '.join(map(str,[1+12*int(key[1:4])+int(key[6:]),*q])))
 cmd=['.local/v7-spec',folder]
 if cfg['aim']!='off':
  off=folder.parent/('%d-%02d'%(cfg['seed'],{6:5,8:7,9:0,11:10}[cfg['case']]))
  if not (off/'done.json').exists():return
  cmd.append(off)
 tag=folder.parent.name+'-'+folder.name
 out=dest/(tag+'.csv')
 with out.open('w') as f:
  f.write('frame,glass,min_deg,core,ring,contrast_delta\n')
  f.flush()
  subprocess.run(cmd,input='\n'.join(rows),text=True,stdout=f,check=True)
 with out.open() as f:a=list(csv.DictReader(f))
 x=[float(r['min_deg']) for r in a if r['min_deg']]
 y=[float(r['contrast_delta']) for r in a if r['contrast_delta']]
 cfg.update(n=len(a),visible=sum(int(r['glass'])>0 for r in a),lit=len(x),minimum=min(x,default=None),median=float(np.median(x)) if x else None,aligned=sum(i<=2 for i in x),tested=len(y),glare=sum(i>=10 for i in y),contrast_median=float(np.median(y)) if y else None)
 print(tag,cfg['minimum'],cfg['aligned'],cfg['glare'],flush=True)
 tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(cfg));tmp.replace(out.with_suffix('.json'))
while True:
 for path in sorted((D/'dense').glob('*/10[01]-??/done.json')):
  if not (dest/(path.parent.parent.name+'-'+path.parent.name+'.json')).exists():check(path.parent)
 if len(list(dest.glob('*.json')))==48 or not (D/'grid.active').exists():break
 time.sleep(30)
