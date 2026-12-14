"""Independent process per trial. Only images, intrinsics and timestamps enter SLAM."""
import numpy as np, json,subprocess,os,itertools,concurrent.futures
from pathlib import Path
from twin.metrics import trajectory
root=Path('.local/v6/orb').resolve()
out=Path('data/v6/orb').resolve()
out.mkdir(exist_ok=True,parents=True)
for prof,w in [('compact',320),('native',640)]:
 template=(root/'Examples/RGB-D/TUM1.yaml').read_text().splitlines()
 params={'Camera1.fx':w/2,'Camera1.fy':w/2,'Camera1.cx':w/2,'Camera1.cy':w*.375,'Camera.width':w,'Camera.height':w*3//4,'Camera.fps':1,'Camera.RGB':0}
 params.update({'Camera1.'+s:0. for s in ['k1','k2','k3','p1','p2']})
 (out/(prof+'.yaml')).write_text('\n'.join(k+': '+str(params[k]) if (k:=x.split(':')[0]) in params else x for x in template)+'\n')
def run(job):
 prof,seed,i,mode,rep=job
 d=Path(f'data/v5/bench/e1a/isaac-{prof}/raw-0/{seed}-{i:03}').resolve()
 tag=f'{prof}-{seed}-{i:02}-{mode}-{rep}'
 file=out/(tag+'.txt')
 done=out/(tag+'.json')
 if done.exists():return json.loads(done.read_text())
 with (out/(tag+'.log')).open('w') as f:
  try:rc=subprocess.run([root/'track',root/'Vocabulary/ORBvoc.txt',out/(prof+'.yaml'),mode,d,file],stdout=f,stderr=f,timeout=90,cwd=out).returncode
  except subprocess.TimeoutExpired:rc=124
 gt=np.loadtxt(d/'groundtruth.txt')
 t=np.loadtxt(file,ndmin=2) if file.exists() and file.stat().st_size else np.empty((0,9))
 sel=t[t[:,1]==2]
 est=sel[:,[0,2,3,4,5,6,7,8]]
 metrics=trajectory(gt,est,mode=='mono')
 frac=len(sel)/len(gt)
 result=dict(profile=prof,seed=seed,case=i,mode=mode,repeat=rep,rc=rc,tracked=frac,failed=bool(rc or frac<.9 or len(t)!=len(gt) or metrics['status']!='ok'),**metrics)
 print(tag,rc,frac,flush=True)
 tmp=done.with_suffix('.tmp');tmp.write_text(json.dumps(result));tmp.replace(done)
 return result
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
  rows=list(ex.map(run,itertools.product(['compact','native'],[100,101],range(12),['mono','rgbd'],range(5))))
 for r in rows:
  base=next(b for b in rows if b['case']==0 and all(b[k]==r[k] for k in ['profile','seed','mode','repeat']))
  r['relative_ate']=None if r['failed'] or base['failed'] or not base['ate_m'] else r['ate_m']/base['ate_m']
 (out/'results.json').write_text(json.dumps(rows))
