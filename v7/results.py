"""Dev report. Every attempted trial including aborts stays in the denominator."""
import json,csv,sys,statistics as st,base64
from pathlib import Path
d=Path('data/v7')
out=Path('releases/v0.7-dev')
out.mkdir(parents=True,exist_ok=True)
def load(p):return json.loads(p.read_text())
def save(name,rows):
 with (out/(name+'.csv')).open('w') as f:
  w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)))
  w.writeheader();w.writerows(rows)
def avg(rows,key):
 v=[r[key] for r in rows if r.get(key)!=None]
 return round(st.mean(v),6) if v else None
runs=[load(p) for p in sorted((d/'orb').glob('*/score.json'))]
base=[r for r in runs if r['setting']=='base']
refs={(r['profile'],r['mode'],r['seed'],r['repeat']):r for r in base if not r['case']}
for r in runs:
 ref=refs.get((r['profile'],r['mode'],r['seed'],r['repeat']))
 r['relative_ate']=r['ate_m']/ref['ate_m'] if r['setting']=='base' and r['full'] and ref and ref['full'] and ref['ate_m'] else None
 r['scope']='full' if r['full'] else 'aborted' if r['rc'] or not r['complete'] else 'partial' if r.get('ate_m')!=None else 'no fit'
save('orb_trials',runs)
old=load(Path('data/v6/orb/camera.json'))
summary=[]
for p in ['compact','native']:
 for m in ['mono','rgbd']:
  select=lambda rows:[r for r in rows if r['profile']==p and r['mode']==m]
  a=select(base);b=select(old)
  if not a:continue
  row=dict(profile=p,mode=m,sparse=avg(b,'tracked'),dense=avg(a,'tracked'),n=len(a),pass90=sum(r['passed'] for r in a),full=sum(r['full'] for r in a),partial=sum(r['scope']=='partial' for r in a),aborted=sum(r['scope']=='aborted' for r in a),no_fit=sum(r['scope']=='no fit' for r in a),peak=max(r['tracked'] for r in a))
  for scope in ['full','partial']:
   for k in ('ate_m','along_m','across_m','rpe_per_m','relative_ate'):
    row[scope+'_'+k]=avg([r for r in a if r['scope']==scope],k)
  summary.append(row)
  print(p,m,len(a),row['dense'],row['pass90'],row['full'])
save('e1a',summary)
spec=[load(p) for p in sorted((d/'spec').glob('*.json'))]
save('specular',spec)
lidar=load(d/'lidar/summary.json');save('e1b',lidar)
ir=load(d/'ir/summary.json');save('e3',ir)
weather=[dict(seed=s,name=k,**r) for s in [100,101] for k,r in load(d/f'kimber/weather-{s}.json')['energy_48h'].items()]
save('weather',weather)
if '--final' in sys.argv:
 assert len(spec)==48 and len(base)==480 and len(refs)==40
 assert all(r['n']==120 for r in summary)
 assert all(load(d/f'route/{s}/complete.json')['frames']==5506 for s in (100,101))
def embed(path):return 'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()
payload=dict(orb=summary,lidar=lidar,ir=ir,weather=weather,spec=spec,trials=runs,images=[embed(d/p) for p in ('rviz.png','ir/view-0.png','ir/view-10.png')])
(out/'SolarLab-Results.html').write_text(Path('v7/view.html').read_text().replace('/*PAYLOAD*/',json.dumps(payload,allow_nan=False)))
