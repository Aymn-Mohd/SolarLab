import os
import json,numpy as np
from pathlib import Path
def load(p):return json.loads(p.read_text())
root=Path(os.environ.get('SOLAR_DRIVE_ROOT','data/v85'));out=[]
for terrain in ['flat','rolling']:
 a=root/('stream-drive-'+terrain);b=root/('full-drive-'+terrain)
 trace=load(root/('drive-'+terrain)/'trace.json')
 run=load(a/'complete.json')
 assert run['checksum']==load(b/'complete.json')['checksum']
 for k in ('plant.json','catalogue.json','base.tum','nav.tum','inspection.tum'):
  assert (a/k).read_bytes()==(b/k).read_bytes()
 h=load(a/'history.json')
 def col(k):return np.array([r[k] for r in trace])
 assert len(trace)==len(h)==320
 for r,t in zip(h,trace):
  assert abs(r['wh']-t['battery_wh'])<1e-9 and np.allclose(t['rad_s'],r['obs']['rad_s'])
  assert abs(np.linalg.norm(np.subtract(r['world']['inspection'][:3],r['world']['base'][:3]))-.6)<1e-6
  assert r['ns']==1802678400000000000+round(t['t']*1e9)
 clear=col('clearance_m');forces=col('contact_n')
 d=np.linalg.norm(np.diff(col('xyz'),axis=0),axis=1).sum()
 drift=np.linalg.norm(col('encoder')[-1,:2]-col('xyz')[-1,:2]+[1,3])
 assert abs(run['meter_wh']-(run['wh']+50)/.9)<1e-8 and (np.diff(col('battery_wh'))>=0).all()
 item=dict(terrain=terrain,meters=d,wh=run['wh'],meter_wh=run['meter_wh'],wh_per_m=run['wh']/d,drift_m=drift,slip_p95=float(np.percentile(abs(col('slip_mps')),95)),penetrations=int((clear<-.01).sum()),lift=int((clear>.01).sum()),zero_force=int((forces<.001).sum()),stalls=int(((col('command')>.3)&(col('speed_mps')<.05)).sum()),roll_pitch_deg=np.max(abs(np.rad2deg(col('rpy')[:,:2])),axis=0).tolist(),resident_changes=sum(x['tiles']!=y['tiles'] for x,y in zip(h,h[1:])),checksum=run['checksum'])
 print(item);out.append(item)
(root/'contact.json').write_text(json.dumps(out,indent=2))
