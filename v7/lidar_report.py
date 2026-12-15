from pathlib import Path
import numpy as np,hashlib,json,csv
root=Path('data/v7/lidar')
cases=[]
for f in sorted(root.glob('10[01]-*/result.json')):
 a=json.loads(f.read_text())
 digest=hashlib.sha256(next((f.parent/'bag').glob('*.mcap')).read_bytes()).hexdigest()
 assert len(a)==3 and all(r['sha256']==digest for r in a)
 assert set(r['method'] for r in a)=={'raw','posts','fast'}
 cases.extend(a)
assert len(cases)==366
def ref(r):
 return r['terrain']=='flat' and r['pitch']==6 and r['geometry']=='portrait' and r['noise']==.02
for r in cases:
 b=next(x for x in cases if ref(x) and x['seed']==r['seed'] and r['method']==x['method'])
 r['relative_ate']=r['ate_m']/b['ate_m'] if r['valid'] and b['valid'] and b.get('ate_m') else None
 r['reference']=ref(r)
with (root/'scores.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in cases for k in r)))
 w.writeheader();w.writerows(cases)
summary=[]
for method in ['raw','posts','fast']:
 for group in ['ref','flat','rolling']:
  a=[r for r in cases if r['method']==method and (ref(r) if group=='ref' else r['terrain']==group)]
  def avg(k):
   v=[r[k] for r in a if r.get(k)!=None]
   return round(float(np.mean(v)),5) if v else None
  row=dict(method=method,group=group,n=len(a),valid=sum(r['valid'] for r in a),**{k:avg(k) for k in ('tracked','gt','path','ate_m','along_m','across_m','rpe_per_m','relative_ate')})
  summary.append(row);print(*row.values())
(root/'summary.json').write_text(json.dumps(summary))
