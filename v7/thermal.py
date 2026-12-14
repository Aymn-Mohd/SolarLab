"""Independent five-module scenes at v6 sampling, no paired normal or truth in detect()."""
import cv2, numpy as np, json, itertools
from pathlib import Path
cv2.setNumThreads(1)
root=Path('data/v7/ir')
root.mkdir(parents=True,exist_ok=True)
def scene(seed,h,poa,delta,sd):
 rng=np.random.default_rng([seed,int(h*10),poa,delta,int(sd*100)])
 scale=np.hypot(640,512)/2/np.tan(np.deg2rad(30.5))/(3.1 if h==.6 else h-1.08)
 w=round(1.134*scale);height=round(2.278*scale*(.32 if h==.6 else np.cos(np.deg2rad(25))))
 # Orthographic mosaic. Retain the field resolution, separate modules by a visible service gap.
 gap=max(8,round(.06*scale));span=w+gap
 t=np.full((height+32,5*span+16),25.,dtype='f')
 y,x=np.ogrid[:height,:w]
 hot=int(rng.integers(5)) if delta else -1
 for k in range(5):
  start=8+k*span
  a=t[16:16+height,start:start+w]
  a[:]=25+.028*poa+rng.normal(0,sd)+.2*(y/height-.5)
  if k==hot:
   spot=((x-w/2)/w*1.134-.05)**2+((y-height/2)/height*2.278+.04)**2<.05**2
   a[spot]+=delta
 t=cv2.GaussianBlur(t,(7,7),1.1)+rng.normal(0,.05,t.shape)
 return np.rint(100*(273.15+t)).astype('<u2'),hot
def detect(raw):
 t=raw.astype(float)/100-273.15
 n,l,stats,_=cv2.connectedComponentsWithStats((t>np.median(t[:5])+3).astype('u1'))
 regions=sorted(stats[1:].tolist())
 assert len(regions)==5
 crops=[t[y+3:y+h-3,x+3:x+w-3] for x,y,w,h,_ in regions]
 med=[np.median(c) for c in crops]
 boxes=[]
 for i,c in enumerate(crops):
  other=np.median(np.delete(med,i))
  n,l,st,_=cv2.connectedComponentsWithStats((c>other+1).astype('u1'))
  for x,y,w,h,a in st[1:].tolist():
   if a>=3:boxes.append([i,regions[i][0]+3+x,regions[i][1]+3+y,w,h,a])
 return boxes
results=[]
for seed,h,p,d,sd in itertools.product(range(100,110),[.6,10,20,30,40],[400,600,800,1000],[0,2,5,10,20,40],[.2,.8]):
 img,label=scene(seed,h,p,d,sd)
 boxes=detect(img)
 hit=sorted(set(b[0] for b in boxes))
 results.append(dict(seed=seed,height=h,poa=p,delta=d,sigma=sd,hot=label,hit=hit,boxes=boxes,eligible=p>=600))
 if seed==100 and h==10 and p==800 and d in (0,10) and sd==.2:
  cv2.imwrite(str(root/f'raw-{d}.png'),img)
  view=cv2.applyColorMap(np.clip((img.astype(float)-28315)*255/6400,0,255).astype('u1'),cv2.COLORMAP_INFERNO)
  for _,x,y,w,hh,_ in boxes:cv2.rectangle(view,(x-3,y-3),(x+w+3,y+hh+3),(0,255,255),1)
  cv2.imwrite(str(root/f'view-{d}.png'),view)
(root/'results.json').write_text(json.dumps(results))
summary=[]
for sd,h in itertools.product([.2,.8],[None,.6,10,20,30,40]):
 a=[r for r in results if r['eligible'] and r['sigma']==sd and (h is None or r['height']==h)]
 neg=[r for r in a if r['delta']==0]
 row=dict(sigma=sd,height=h,negatives=len(neg)*5,false_alarms=sum(len(r['hit']) for r in neg),positive_per_delta=len(neg),hits=[sum(r['hot'] in r['hit'] for r in a if r['delta']==d) for d in [2,5,10,20,40]])
 summary.append(row);print(row)
(root/'summary.json').write_text(json.dumps(summary))
