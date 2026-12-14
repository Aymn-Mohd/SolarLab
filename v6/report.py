"""Regenerate dev-only tables, with independent conditions and trial failures visible."""
import json,statistics as st,numpy as np,csv,re,sys
from pathlib import Path
d=Path('data/v6');out=Path('releases/v0.6-dev');out.mkdir(parents=True,exist_ok=True)
def read(p):return json.loads((d/p).read_text())
def save(name,rows):
 with (out/(name+'.csv')).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
  w.writeheader();w.writerows(rows)
def mean(rows,key):
 a=[r[key] for r in rows if r.get(key)!=None]
 return round(st.mean(a),6) if a else None
results={'dense':read('corridor/scores.json')}
save('dense',results['dense'])
orb=read('orb/camera.json')
save('orb_trials',orb)
results['orb']=[]
for p in ['compact','native']:
 for m in ['mono','rgbd']:
  a=[r for r in orb if r['profile']==p and r['mode']==m]
  results['orb'].append(dict(profile=p,mode=m,runs=len(a),fail=sum(r['failed'] for r in a),tracked=mean(a,'tracked'),max_track=max(r['tracked'] for r in a),partial_ate=mean(a,'ate_m'),partial_along=mean(a,'along_m'),partial_across=mean(a,'across_m'),partial_rpe=mean(a,'rpe_per_m'),relative=mean(a,'relative_ate')))
save('e1a',results['orb'])
ang=read('angles.json')
save('specular',ang)
results['angles']=[]
for az in [180,270]:
 for el in [15,35,55,75]:
  a=[r['min_glass_angle_deg'] for r in ang if r['azimuth']==az and r['elevation']==el and r['case'] not in [1,2,3,4]]
  results['angles'].append(dict(az=az,el=el,n=len(a),min=min(a),median=st.median(a),max=max(a)))
kiss=read('kiss/results.json')
save('kiss_trials',[{**r,**r['case']} for r in kiss])
results['lidar']=[]
for seed in [100,101]:
 a=[r for r in kiss if r['seed']==seed];ref=[r for r in a if r['case']['reference']]
 for label,rows in [('KISS posts · ref',ref),('KISS posts · grid',a),('FAST-LIO2 · analytic',[read(f'lio/{seed}/score.json')])]:
  results['lidar'].append(dict(seed=seed,method=label,runs=len(rows),fail=sum(r['failed'] for r in rows),path=mean(rows,'path_m') or mean(rows,'path'),**{k:mean(rows,k) for k in ['ate_m','along_m','across_m','rpe_per_m','relative_ate']}))
save('e1b',results['lidar'])
results['ir']=[]
ir=read('ir/results.json');save('thermal_trials',ir)
for h in [.6,10,20,30,40]:
 for valid in [True,False]:
  a=[r for r in ir if r['altitude']==h and r['eligible']==valid]
  results['ir'].append(dict(h=h,eligible=valid,n=len(a)//6,**{str(t):sum(r['detected'] for r in a if r['delta']==t) for t in [0,2,5,10,20,40]}))
save('e3',results['ir'])
results['vpr']=[];allrows=[]
for m in ['thumb','mix','boq','netvlad']:
 a=read(f'vpr/{m}.json')
 allrows.extend(a)
 for land in [0,1]:
  b=[r for r in a if r['landmarks']==land]
  results['vpr'].append(dict(model=m,landmarks=land,**{k:sum(r[k] for r in b) for k in ['n','correct','right_row_wrong_position','wrong_row']},wrr=mean(b,'wrr'),chance=.8,recall=mean(b,'recall_at_1')))
save('e2',results['vpr']);save('retrieval_trials',allrows)
results['weather']=read('paired/checked.json')
for k,v in read('weather_mae.json').items():results['weather'][k]['rtx_mae']=v
save('weather',[dict(condition=k,**r) for k,r in results['weather'].items()])
results['perf']=[]
for op in ['twin','model','flow','studio']:
 row=dict(task=op)
 for tag in ['before','after']:
  files=[(d/f'paired-{i}-{tag}/{op}.time').read_text() for i in range(1,4)]
  time=[re.search(r'Elapsed.*\): (.*)',s)[1].split(':') for s in files]
  vals=[float(m)*60+float(s) for m,s in time]
  row[tag]=vals;row[tag+'_median']=st.median(vals)
  row[tag+'_rss_kib']=[int(re.search(r'Maximum resident set size .*: (\d+)',s)[1]) for s in files]
 results['perf'].append(row)
save('paired_perf',results['perf'])
for key in ['cost','overlap','cuda','kimber']:
 if (d/(key+'.json')).exists():results[key]=read(key+'.json')
(out/'measurements.json').write_text(json.dumps(results,indent=2))
