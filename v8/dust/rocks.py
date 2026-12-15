"""Optional synthetic site stress profile, independent of deposition and PV."""
import numpy as np,json,math,hashlib
from pathlib import Path
from v8.farm import Farm
def generate(seed,k=0,terrain='flat'):
 if seed not in range(100,110) or not 0<=k<=.35:raise ValueError('dev seed or k')
 farm=Farm(dict(seed=seed,rows=5,columns=12,terrain=terrain,features=dict(markers=True,inverters=True,combiners=True)))
 rng=np.random.default_rng([seed,7578])
 xmin,xmax,ymin,ymax=-1,7,1.25,4.75
 area=(xmax-xmin)*(ymax-ymin)
 F=lambda d:k*math.exp(-(1.79+.152/k)*d) if k else 0.
 rocks=[];bins=[];excluded=0
 bounds=[.52,.36,.25,.16,.1,.06]
 for hi,lo in zip(bounds,bounds[1:]):
  target=area*(F(lo)-F(hi));placed=0;tries=0;count=0
  while target-placed>=math.pi*(lo/2)**2 and tries<3000:
   tries+=1
   diameter=min(rng.uniform(lo,hi),2*math.sqrt((target-placed)/math.pi));r=diameter/2
   x,y=rng.uniform(xmin+r,xmax-r),rng.uniform(ymin+r,ymax-r)
   if abs(y-3)<.55+r or x<.7 or any((x-a['x'])**2+(y-a['y'])**2<(r+a['d']/2+.012)**2 for a in rocks):
    excluded+=1;continue
   if any(abs(x-o['center'][0])<=o['size'][0]/2+r and abs(y-o['center'][1])<=o['size'][1]/2+r for o in farm.catalogue):
    excluded+=1;continue
   rocks.append(dict(id='stone_%04d'%len(rocks),x=x,y=y,z=farm.height(x,y),d=diameter,h=diameter*rng.uniform(.35,.62)))
   placed+=math.pi*r*r;count+=1
  bins.append(dict(lo_m=lo,hi_m=hi,target_fraction=target/area,achieved_fraction=placed/area,n=count,attempts=tries))
 return dict(seed=seed,k=k,terrain=terrain,area_m2=area,bounds_m=[xmin,xmax,ymin,ymax],excluded_attempts=excluded,target=F(.06)-F(.52),achieved=sum(b['achieved_fraction'] for b in bins),bins=bins,rocks=rocks)
if __name__=='__main__':
 d=Path('data/v8dust')
 for s in [100,101]:
  assert not generate(s)['rocks']
  a=generate(s,.13);assert a==generate(s,.13)
  for i,v in enumerate(a['rocks']):
   assert abs(v['y']-3)>=.55+v['d']/2
   for w in a['rocks'][:i]:assert math.hypot(v['x']-w['x'],v['y']-w['y'])>=(v['d']+w['d'])/2
  print(s,len(a['rocks']),a['target'],a['achieved'],a['excluded_attempts'])
  (d/f'rocks-{s}.json').write_text(json.dumps(a))
