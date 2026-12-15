"""Single-module IR segmentation and calibrated normal control. All thresholds exploratory."""
import cv2,numpy as np,json
from pathlib import Path
cv2.setNumThreads(1)
def segment(img):
 t=img.astype('f')*.01-273.15
 floor=float(np.median(t[:16]))
 n,labels,stats,_=cv2.connectedComponentsWithStats((t>floor+3).astype('u1'))
 if n<2:raise ValueError('no module')
 mask=(labels==1+stats[1:,4].argmax()).astype('u1')
 return t,cv2.erode(mask,np.ones((5,5),'u1')).astype(bool)
def detect(img,normal,poa):
 t,mask=segment(img)
 excess=t-normal
 n,labels,stats,_=cv2.connectedComponentsWithStats((mask&(excess>1)).astype('u1'))
 boxes=[]
 for i in range(1,n):
  x,y,w,h,area=map(int,stats[i])
  if area<3:continue
  delta=float(np.median(excess[labels==i]))
  boxes.append(dict(x=x,y=y,w=w,h=h,area=area,delta=delta,category='high' if delta>=10 else 'moderate' if delta>=5 else 'candidate'))
 ok=poa>=600 and mask.sum()>=100 and t.max()<150
 return dict(eligible=bool(ok),panel_pixels=int(mask.sum()),boxes=boxes,detected=bool(boxes),normal_c=float(normal))
def main():
 root=Path('data/v6/ir');root.mkdir(exist_ok=True)
 results=[]
 for d in sorted(Path('data/v5/bench/e3/prescribed/raw-0').glob('10[01]-???')):
  cfg=json.loads((d/'config.json').read_text())
  imgs=[cv2.imread(str(f),-1) for f in sorted((d/'thermal').glob('*.png'))]
  t,mask=segment(imgs[0])
  normal=np.median(t[mask])
  for img,line in zip(imgs,(d/'frames.jsonl').read_text().splitlines(),strict=True):
   report=detect(img,normal,cfg['case']['poa'])
   dt=json.loads(line)['label']['delta']
   results.append(dict(seed=cfg['seed'],**cfg['case'],delta=dt,**report))
   if d.name in ['100-002','100-018']:
    view=cv2.applyColorMap(np.clip((img.astype(float)/100-273.15-normal+5)*9,0,255).astype('u1'),cv2.COLORMAP_INFERNO)
    for b in report['boxes']:
     x,y=b['x'],b['y'];cv2.rectangle(view,(x-3,y-3),(x+b['w']+3,y+b['h']+3),(0,255,255),2)
    cv2.imwrite(str(root/f'{d.name}-{dt}.png'),view)
 assert len(results)==240
 (root/'results.json').write_text(json.dumps(results))
 for dt in [0,2,5,10,20,40]:
  rows=[r for r in results if r['delta']==dt and r['eligible']]
  print(dt,sum(r['detected'] for r in rows),len(rows))
if __name__=='__main__':main()
