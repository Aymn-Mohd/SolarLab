import numpy as np,json,sys
from pathlib import Path
root=Path('data/v8')/sys.argv[1]
summary=[]
for k in ['flat','uphill','downhill','cross','ruts','wet']:
 a=json.loads((root/(k+'.json')).read_text())
 def value(key):return np.asarray([r[key] for r in a])
 assert len(a)==150
 positions=value('xyz')
 path=np.linalg.norm(np.diff(positions,axis=0),axis=1).sum()
 slip=value('slip_mps');clear=value('clearance_m');cf=value('contact_n')
 err=np.linalg.norm(positions[:,:2]-positions[0,:2]-(value('encoder')[:,:2]-value('encoder')[0,:2]),axis=1)
 summary.append(dict(case=k,path_m=float(path),wh=a[-1]['battery_wh'],wh_m=a[-1]['battery_wh']/max(path,.0001),encoder_max_m=float(err.max()),slip_rms=float(np.mean(slip**2)**.5),peak_tilt_deg=np.rad2deg(abs(value('rpy')[:,:2])).max(0).tolist(),min_clearance_m=float(clear.min()),penetration=int((clear<-.01).any(1).sum()),lift=int(((clear>.01)&(cf<1)).any(1).sum()),stall=int(((value('command')>.2)&(abs(value('speed_mps'))<.02)).sum()),contact_n=float(np.median(cf.sum(1))),resets=0))
 print(k,*[round(v,4) if isinstance(v,float) else v for v in list(summary[-1].values())[1:]])
(root/'summary.json').write_text(json.dumps(summary,indent=2))
