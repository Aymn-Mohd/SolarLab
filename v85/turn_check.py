from pathlib import Path
import json,numpy as np
from v85.diagnose import texture
root=Path('data/v85');out=[]
for seed in [100,101]:
 for case in ('plain','service','abrupt','dim'):
  d=root/f'turn-{seed}-{case}'
  traces=json.loads((d/'frames.json').read_text());info=json.loads((d/'done.json').read_text())
  assert len(traces)==641 and np.all(np.diff([a['ns'] for a in traces])==50000000)
  poses=np.array([[a['x'],a['y'],*a['inspection']] for a in traces])
  if case=='plain':control=poses
  assert np.max(abs(control[:,:5]-poses[:,:5]))<1e-7
  assert np.min(abs((control[:,5:]*poses[:,5:]).sum(1)))>.999999
  assert info['shutter']==(100 if case=='dim' else 50)
  stats=texture(d)
  for row in json.loads((d/'scores.json').read_text()):
   if not row['valid']:assert row['ate'] is None and row['rpe'] is None
   out.append(dict(row | info,texture=stats[row['view']],yaw_jump_deg=float(np.rad2deg(abs(np.diff([x['yaw'] for x in traces])).max()))))
(root/'turns.json').write_text(json.dumps(out,indent=2))
print('TURN_CHECK',len(out),sum(x['valid'] for x in out))
