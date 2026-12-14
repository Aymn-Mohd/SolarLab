"""Optional synthetic 72-cell series model. Never multiply a second dust loss into this output."""
import json,hashlib,csv,datetime,sys,math
import numpy as np
from pathlib import Path
def hourly(path):
 raw=path.read_bytes();meta=json.loads(path.with_suffix('.json').read_text())
 for k in ['source','type','horizon','tilt_deg','azimuth_deg','convention','units']:assert k in meta
 assert meta['type'] in ('historical','typical','synthetic')
 rows=list(csv.DictReader(raw.decode().splitlines()))
 last=None
 for row in rows:
  t=datetime.datetime.fromisoformat(row['utc'])
  assert t.utcoffset()==datetime.timedelta(0) and (not last or (t-last).total_seconds()==3600)
  last=t
  for k in ('beam_poa','sky_poa','ground_poa','rain_mm'):
   v=float(row[k]);assert math.isfinite(v) and v>=0
   assert abs(sum([v/60]*60)-v)<1e-7
 return dict(**meta,sha256=hashlib.sha256(raw).hexdigest()),rows
def string(trans,watts=570):
 # 12x6 cells, column pairs per protected substring, series modules.
 # Piecewise straight I-V knee. 90% Voc at I_mp, zero at 1.06 I_mp.
 t=np.asarray(trans).reshape(-1,12,3,2).transpose(0,2,1,3).reshape(-1,24)
 assert np.all((t>=0)&(t<=1))
 imp=watts/42
 current=np.unique(np.r_[np.linspace(0,1.06*imp,301),np.unique(t)*imp])
 ratio=current[:,None]/np.maximum(t.reshape(1,-1)*imp,1e-9)
 v=(42/.9/72)*np.where(ratio<=1,1-.1*ratio,.9*(1.06-ratio)/.06)
 groups=v.reshape(len(current),-1,24).sum(2)
 volts=np.maximum(-.5,groups);power=current*volts.sum(1);k=power.argmax()
 return dict(w=float(power[k]),v=float(volts[k].sum()),a=float(current[k]),bypass=np.flatnonzero(groups[k]<-.5).tolist(),panels=(current[k]*volts[k].reshape(-1,3).sum(1)).tolist())
def masks():
 clean=np.ones((12,12,6))
 for k in ['clean','cloud','shadow','uniform','edge','substring','blind_shadow']:
  t=clean.copy()
  if k in ['uniform','cloud','blind_shadow']:t*=.9
  if k=='edge':t[:,10:,:]=.4
  if k=='substring':t[:,:,:2]=.7
  if k=='shadow':t[3:5,3:8,2:4]=.18
  yield k,t
def study(seed,n=12,strings=1,cap=6000.,eff=.96):
 if not 100<=seed<=109 or not 1<=n<=12 or strings<=0 or cap<=0 or not 0<eff<=1:raise ValueError
 ref=string(np.ones((n,12,6)))['w'];rng=np.random.default_rng(seed)
 rows=[];cases={}
 for name,t in masks():
  t=t[:n];r=string(t)
  dust=name in ('uniform','edge','substring')
  # Separate observations: calibrated clean DC prediction, diffuse ochre color and measured DC.
  rgb=np.broadcast_to([35.,58.,95.],(*t.shape,3)).copy()
  if dust:rgb+=(1-t[...,None])*[110,60,12]
  else:rgb*=t[...,None]
  rgb+=rng.normal(0,1,rgb.shape)
  ratio=r['w']/ref+rng.normal(0,.004)
  color=float(np.mean(rgb[...,0]-rgb[...,2])+60)/98
  cases[name]=dict(optical=float(t.mean()),electrical_ratio=r['w']/ref,**r)
  if dust:assert abs(t.mean()-.9)<1e-10
  def export(w):return min(cap,w*strings*eff)
  for mode in ['power','image','fusion']:
   estimate=decision(mode,ratio,color)
   action=estimate<.95
   after=ref if dust and action else r['w']
   gross=(export(after)-export(r['w']))*5/1000
   if not dust:assert gross==0
   inspect=0 if mode=='power' else 85*120/3600
   travel=85*60/3600 if action else 0
   charge=(inspect+travel+50*action)/.9
   rows.append(dict(seed=seed,case=name,mode=mode,clean=bool(action),unnecessary=int(action and not dust),miss=int(not action and dust),inspection_wh=inspect,travel_s=60*action,charge_wh=charge,net_kwh=gross-charge/1000,gross=gross,error_pp=100*abs(estimate-r['w']/ref),clipped=r['w']*strings*eff>cap))
 assert abs(cases['blind_shadow']['w']-cases['uniform']['w'])<1e-8
 return cases,rows
def decision(mode,measured_ratio,color):
 if mode=='power':return min(1.,max(0.,measured_ratio))
 if mode=='image':return min(1.,max(0.,1-color))
 return min(1.,max(0.,measured_ratio)) if color>.035 else 1.
def shade(obj,all_objects,az,elev):
 from .sensors import normal
 R=normal(obj);c=np.array(obj['center']);w,l,h=obj['size']
 x,y=np.meshgrid((np.arange(6)+.5)/6-.5,(np.arange(12)+.5)/12-.5)
 pos=c+np.stack([w*x,l*y,x*0+h/2],-1).reshape(-1,3)@R.T
 a,e=np.deg2rad([az,elev]);sun=np.array([np.cos(e)*np.sin(a),np.cos(e)*np.cos(a),np.sin(e)])
 hit=np.zeros(72,bool)
 if sun@R[:,2]<=0:return np.ones((12,6),bool)
 for o in all_objects:
  if o['id']==obj['id']:continue
  M=normal(o);q=(np.array(o['center'])-pos)@M;v=sun@M;v[abs(v)<1e-10]=1e-10
  b=np.array(o['size'])/2
  t1=(q-b)/v;t2=(q+b)/v
  hit|=np.maximum(t1,t2).min(1)>np.maximum(0,np.minimum(t1,t2).max(1))
 return hit.reshape(12,6)
if __name__=='__main__':
 out=Path('data/v8/pv');out.mkdir(exist_ok=True,parents=True)
 cases,rows=study(100);rows+=study(101)[1]
 (out/'study.json').write_text(json.dumps(dict(cases=cases,rows=rows),indent=1))
 for k,c in cases.items():print(k,c['optical'],round(c['electrical_ratio'],4),len(c['bypass']))
 assert cases['clean']['w']==6840 or abs(cases['clean']['w']-6840)<1e-8
 assert len(cases['shadow']['bypass'])>0
 for mode in ('power','image','fusion'):
  a=[r for r in rows if r['mode']==mode]
  print(mode,sum(r['unnecessary'] for r in a),sum(r['miss'] for r in a),sum(r['net_kwh'] for r in a),np.mean([r['error_pp'] for r in a]))
