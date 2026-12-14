"""Off-camera wash check, observational retrieval probes, monthly offline weather and accounting."""
import json,sys,hashlib,subprocess,datetime
from pathlib import Path
import numpy as np,cv2
from .pv import hourly,string,shade
from .farm import Farm,TileCache
D=Path('data/v8')
def wash(seed):
 f=Farm(dict(seed=seed,rows=5,columns=12,terrain='flat'))
 q=TileCache(f,tile_m=4.,radius_m=7.);pid='r001_p000'
 copies=[]
 for streamed in (False,True):
  spec=dict(seed=seed,rows=5,columns=12,times=[0,60,43200,86400])
  p=list(map(json.loads,subprocess.check_output(['node','v8/plant.mjs'],input=json.dumps(spec).encode()).splitlines()))
  records=[]
  for x,t in zip((1,17,17,1),p):
   if streamed:q.update(x,3,0,0)
   resident=q.objects if streamed else f.by_id
   assert (pid in resident)==(not streamed or x==1)
   records.append(dict(id=pid,seconds=t['t'],sr=t['sr'][1],panel_dc=t['dc'][1]/12,ac_wh=t['wh'][1]/12,temp=t['temp']))
  copies.append(records)
 assert copies[0]==copies[1] and records[2]['sr']==.998 and records[3]['sr']>.99
 return records
def month(path,mppt_strings=1,cap_w=6000,eff=.96):
 meta,records=hourly(path);months={}
 for r in records:
  key=r['utc'][:7];m=months.setdefault(key,dict(poa_kwh_m2=0,ideal_wh=0,shade_wh=0,dust_wh=0,inverter_wh=0,clip_wh=0,ac_wh=0,robot_wh=0,shade_hours=0))
  beam,sky,gnd=[float(r[k]) for k in ['beam_poa','sky_poa','ground_poa']]
  poa=beam+sky+gnd
  if not 0<=poa<=1000:raise ValueError('I-V teaching profile supports 0–1000 W/m²')
  shade_fraction=float(r['shade']);loss=float(r['loss'])
  if not 0<=shade_fraction<=1 or not 0<=loss<=1:raise ValueError
  t=np.full((12,12,6),poa/1000)
  powers=[]
  for k in range(3):
   if k==1:t[:,:round(shade_fraction*12),:]-=beam/1000
   if k==2:t*=1-loss
   powers.append(string(t.clip(0,1))['w']*mppt_strings)
  a,b,c=powers
  m['shade_hours']+=int(shade_fraction>0 and beam>0);m['poa_kwh_m2']+=poa/1000
  for k,v in zip(('ideal_wh','shade_wh','dust_wh','inverter_wh','clip_wh','ac_wh','robot_wh'),(a,a-b,b-c,c*(1-eff),max(0,c*eff-cap_w),min(cap_w,c*eff),float(r['robot_meter_wh']))):m[k]+=v
 for m in months.values():
  assert abs(m['ideal_wh']-sum(m[k] for k in ('shade_wh','dust_wh','inverter_wh','clip_wh','ac_wh')))<1e-6
  m['net_wh']=m['ac_wh']-m['robot_wh'];m['yield_kwh_kwp']=m['ac_wh']/(6840*mppt_strings)
  m['pr']=m['yield_kwh_kwp']/m['poa_kwh_m2'] if m['poa_kwh_m2'] else None
 return dict(source=meta,months=months)
if __name__=='__main__':
 if len(sys.argv)>1:print(json.dumps(month(Path(sys.argv[1])),indent=1));sys.exit()
 d=D/'pv'
 (d/'overnight.json').write_text(json.dumps([wash(s) for s in (100,101)]))
 path=d/'fixture.csv'
 path.write_text('utc,beam_poa,sky_poa,ground_poa,rain_mm,shade,loss,robot_meter_wh\n'+''.join(f'2027-02-15T{i:02}:00:00+00:00,{max(0,850-130*abs(i-8))},{90 if 2<=i<=14 else 0},0,0,{.25 if i==4 else 0},.1,{55.55556 if i==20 else 0}\n' for i in range(24)))
 path.with_suffix('.json').write_text(json.dumps(dict(source='synthetic 24 h fixture',type='synthetic',horizon='none',tilt_deg=25,azimuth_deg=180,convention='UTC hourly mean POA, all sky, rain separate, prescribed loss',units='W/m2, mm, fraction, Wh')))
 (d/'monthly.json').write_text(json.dumps(month(path),indent=1))
 print('PASS wash during eviction, reloaded identity, paired Wh, monthly waterfall')
