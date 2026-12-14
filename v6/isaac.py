"""Prepare renderer inputs from the actual JS plant clock, absolute ENU camera, frozen light between plant samples."""
from tools.dubai_scene import panel_texture
from pathlib import Path
import json,subprocess,numpy as np
from PIL import Image
root=Path('data/v6/paired').resolve()
def prep(d,c,s,l,poses):
 if (d/'render.json').is_file():return
 d.mkdir(exist_ok=True,parents=True)
 a=json.loads(Path('data/v5/rtx/compact/100-00/snapshot.json').read_text())
 env=s['surface']
 a.update(poses=poses,panels={p['id']:[p['x'],p['y'],p['z'],0,c['tilt']] for p in l['panels']},case={'surface':env},materials={},states=[dict(s['sun'],dni=float(np.mean([p['dni'] for p in s['panels']])),dhi=float(np.mean([p['dhi'] for p in s['panels']])))])
 y,x=np.mgrid[:512,:256];w=np.sin(np.deg2rad(env['bearing']))
 for i,p in enumerate(s['panels']):
  k=p['id'];file=d/(k+'.png')
  im=np.array(panel_texture(100,k,p['sr'])[0],float)
  shift=(1-p['sr'])*(.32*(y/511)**4+.22*w*(x/255-.5))
  im+=(np.array([184,155,112])-im)*shift[:,:,None]
  bead=(np.sin(x*.91+y*.27)+np.sin(y*.74-x*.23)>1.91)
  trail=abs(np.sin(x*.17+.2*np.sin(y*.03)))**24
  im+=env['wet']*(bead*65+trail*22)[:,:,None]
  im-=env['mud'][p['row']]*trail[:,:,None]*400
  Image.fromarray(np.uint8(np.clip(im,0,255))).save(file)
  a['materials'][k]=str(file)
 (d/'snapshot.json').write_text(json.dumps(a))
 print(d,flush=True)
for name in ['clean','dry','light','heavy','reverse','haze','cloud','hot','cold']:
 v=json.loads((root/(name+'.json')).read_text())
 prep(root/name,v['c'],v['s'],v['layout'],[[6,3,0,0,600]])
cfg=dict(studio=dict(coupled=1,dust=16,wind=8,bearing=90,cover=0),seed=100,duration=5,sensor_rate=20,period=10,events=[])
fp=root/'preset.json';fp.write_text(json.dumps(cfg))
rows=[json.loads(line) for line in subprocess.check_output(['node','twin/clock.mjs',fp],text=True).splitlines()]
def pose(s):
 r=s['rover'];return [r['x'],r['y'],np.rad2deg(r['yaw']),r['corridor'],s['t']]
v=rows[0]
prep(root/'live',v['checkpoint']['state']['c'],v['s'],v['layout'],[pose(r['s']) for r in rows])
