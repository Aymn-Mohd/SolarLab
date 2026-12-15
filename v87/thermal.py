"""Independent five-module scenes at v6 sampling, no paired normal or truth in detect()."""
import cv2, numpy as np, json, itertools
from pathlib import Path
cv2.setNumThreads(1)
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

import time,resource
def paired(raw,context=None):
 # Estimate exact Celsius medians from the integer order statistics, including half bins.
 def median(a):
  lo=(a.size-1)//2;hi=a.size//2
  mn,mx,_,_=cv2.minMaxLoc(a)
  hist=cv2.calcHist([a],[0],None,[int(mx-mn)+1],[mn,mx+1]).ravel().cumsum()
  x,y=hist.searchsorted([lo+1,hi+1])+int(mn)
  return ((x/100-273.15)+(y/100-273.15))/2,(x+y)/2,mx
 def above(x):
  t=int(round((x+273.15)*100))
  return t-1 if t/100-273.15>x else t
 n,l,stats,_=cv2.connectedComponentsWithStats(cv2.compare(raw,above(median(raw[:5])[0]+3),cv2.CMP_GT),connectivity=8,ltype=cv2.CV_16U)
 regions=sorted(stats[1:].tolist());assert len(regions)==5
 crops=[raw[y+3:y+h-3,x+3:x+w-3] for x,y,w,h,_ in regions]
 med,background,maximum=zip(*(median(c) for c in crops))
 if context is not None:context.update(r=regions,bg=background)
 out=[]
 for i,c in enumerate(crops):
  v=sorted(med[:i]+med[i+1:]);cut=above((v[1]+v[2])/2+1)
  if maximum[i]<=cut:continue
  n,l,st,_=cv2.connectedComponentsWithStats(cv2.compare(c,cut,cv2.CMP_GT),connectivity=8,ltype=cv2.CV_16U)
  for x,y,w,h,a in st[1:].tolist():
   if a>=3:out.append([i,regions[i][0]+3+x,regions[i][1]+3+y,w,h,a])
 return out
def local(raw,boxes,context=None):
 # Reject a uniform whole-panel change using an independent within-module contrast test.
 # No labels or mask input.
 if not boxes:return []
 if context is None:
  context={}
  paired(raw,context)
 r=context['r']
 out=[]
 for b in boxes:
  i,x,y,w,h,area=b
  X,Y,W,H,_=r[i]
  bg=context['bg'][i]
  if area<.25*W*H and np.count_nonzero(raw[y:y+h,x:x+w]>bg+100)>=3:out.append(b)
 return out
def study(root,extended=False):
 root.mkdir(parents=True,exist_ok=True)
 timing=[[],[]]
 results=[]
 for seed,h,p,d,sd in itertools.product(range(100,110),[.6,10,20,30,40],[400,600,800,1000],[0,2,5,10,20,40],[.2,.8]):
  img,label=scene(seed,h,p,d,sd)
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  if extended:
   context={}
   v=[None,None]
   for k in ([0,1] if len(results)%2 else [1,0]):
    start=time.perf_counter()
    v[k]=paired(img,context) if k else detect(img);timing[k].append(1000*(time.perf_counter()-start))
   assert v[0]==v[1]
   boxes=v[1];contrast=local(img,boxes,context)
  else:boxes=detect(img)
  hit=sorted(set(b[0] for b in boxes))
  results.append(dict(seed=seed,height=h,poa=p,delta=d,sigma=sd,hot=label,hit=hit,**(dict(contrast=sorted(set(b[0] for b in contrast))) if extended else {}),boxes=boxes,eligible=p>=600))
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
  if extended:row.update(local_false=sum(len(r['contrast']) for r in neg),local_hits=[sum(r['hot'] in r['contrast'] for r in a if r['delta']==d) for d in [2,5,10,20,40]])
  summary.append(row);print(row)
 (root/'summary.json').write_text(json.dumps(summary))

 if extended:(root/'timings.json').write_text(json.dumps(dict(n=len(results),exact=True,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,timings=[dict(ms=np.percentile(a,[50,95]).tolist(),seconds=sum(a)/1000) for a in timing])))
