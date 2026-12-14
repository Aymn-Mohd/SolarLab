"""Bake the experimental world-space material once. All lengths below in metres."""
from pathlib import Path
import cv2,numpy as np,json,sys
cv2.setNumThreads(1)
root=Path('data/v86')
def source(name):
 return [cv2.imread(str(root/'assets'/f'{name}_{k}_1k.jpg'),flag) for k,flag in [('diff',1),('nor_gl',1),('rough',0)]]
def bake(seed,name='desert',n=4096):
 assert seed in range(100,110)
 out=root/f'{name}-{seed}';out.mkdir(exist_ok=False)
 items=json.loads(Path(f'data/v8/stream-{seed}-5-flat/catalogue.json').read_text())
 mats=list(map(source,['sand_01','dirt','gravel_ground_01']))
 rng=np.random.default_rng(seed)
 phase=rng.uniform(0,6.28,8);offset=rng.uniform(0,1024,(3,2,2))
 images=[np.empty((n,n,c),np.uint8) for c in [3,3,1]]
 for i in range(0,n,128):
  if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
  y,x=np.mgrid[i:i+128,:n].astype('f');x=(x+.5)*44/n-14;y=32-(y+.5)*44/n
  noise=sum(np.sin(x*a+y*b+f) for a,b,f in zip([.9,-1.5,4,11,21],[.35,1,2,-7,12],phase))*.2
  lane=abs((y%6)-3)+.19*noise+.06*np.sin(x*.88+phase[6])
  dirt=np.clip((1.13-lane)*3,0,1)
  near=np.minimum(abs(x+1.9),abs(x-16.4))
  for p in items:
   if p['kind']=='panel':continue
   a,b,_=p['center'];near=np.minimum(near,np.hypot(x-a,y-b))
  gravel=np.clip((1.45-near-.32*noise)*2.3,0,1)
  grain=.96+.13*noise-.13*np.exp(-((lane-.48)/.14)**2)
  ripple=np.sin(27*x+5*y+2*np.sin(y*2)+phase[5])*np.clip(1-dirt-gravel,0,1)*np.clip(noise+.18,0,1)
  val=[np.zeros((128,n,c),'f') for c in [3,3,1]]
  for m,(maps,mask) in enumerate(zip(mats,[(1-gravel)*(1-dirt),dirt*(1-gravel),gravel])):
   mix=.5+.39*np.sin(.76*x-.5*y+phase[m]+noise)
   for j,(co,si) in enumerate([(1.,0.),(.6,.8)]):
    s=[4.8,3.7,3.1][m]*(1 if j==0 else .81)
    u=((co*x-si*y+.08*noise)*1024/s+offset[m,j,0]).astype('f')
    v=(-(si*x+co*y+.05*noise)*1024/s+offset[m,j,1]).astype('f')
    for k,img in enumerate(maps):
     z=cv2.remap(img,u,v,cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP).astype('f')
     if k==1:
      a,b=z[:,:,2]-127.5,z[:,:,1]-127.5
      z[:,:,2]=127.5+co*a+si*b;z[:,:,1]=127.5-si*a+co*b
     if k==2:z=z[:,:,None]
     if k==0:z*=np.array([[.92,1.06,1.17],[1.13,1.19,1.19],[.94,.96,1.]][m],'f')
     val[k]+=z*(mask*(mix if j==0 else 1-mix))[...,None]
  val[0]*=(grain+.11*ripple)[...,None]
  val[1][:,:,2]+=ripple*34
  normal=val[1]/127.5-1
  val[1]=127.5*(1+normal/np.maximum(.01,np.linalg.norm(normal,axis=-1,keepdims=True)))
  val[2]=np.maximum(val[2],213)
  for a,b in zip(images,val):a[i:i+128]=np.clip(b,0,255)
 for k,a in zip(['color','normal','rough'],images):
  assert cv2.imwrite(str(out/(k+'.jpg')),a,[cv2.IMWRITE_JPEG_QUALITY,95])
 print(out,flush=True)
if __name__=='__main__':
 for seed in sys.argv[1:]:bake(int(seed))
