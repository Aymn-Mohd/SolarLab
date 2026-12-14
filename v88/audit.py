import cv2,numpy as np,sys,json
from pathlib import Path
site,out,metrics=map(Path,sys.argv[1:])
def load(file):return json.loads(file.read_text())
data=load(site/'sensors/summary.json')
summary={k:data[k] for k in ('seed','layout','preset','crop_pixels','crop_returns')}
summary['device_peak_mib']=max(int(line.split(',')[1]) for line in metrics.read_text().splitlines() if line.strip())
for name in ['overview','ground','rover']:
 img=cv2.imread(str(out/(name+'.png')))
 assert img.shape==(540,960,3) and img.std()>4
if (out/'done.json').exists():
 clip=load(out/'done.json');assert clip['layout']==data['layout']
 frames=load(out/'frames.json');assert len(frames)==clip['n']
 assert np.all(np.diff([r['ns'] for r in frames])==50000000)
 prev=None;diff=[]
 for row in frames:
  img=cv2.imread(str(out/'nav/rgb'/(row['tag']+'.png')))
  z=cv2.imread(str(out/'nav/depth'/(row['tag']+'.png')),-1)
  assert z.dtype==np.uint16 and z.shape==img.shape[:2]==(240,320) and (z>0).sum()>1000
  if prev is not None:diff.append(float(cv2.absdiff(img,prev).mean()))
  prev=img
 assert min(diff)>0
 summary.update(frames=len(frames),capture_s=clip['wall_s'],min_rgb_change=min(diff),orb=load(out/'scores.json')[0],boq=load(out/'boq.json'))
with (out/'audit.json').open('x') as f:json.dump(summary,f,indent=2)
print(summary)
