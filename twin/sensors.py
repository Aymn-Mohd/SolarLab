"""Small analytic sensor backend for software tests. All coordinates ENU metres."""
import math
import cv2
import numpy as np

W,H,F=128,96,64.
V,U=np.mgrid[:H,:W]
X=(U+.5-W/2)/F
Z=(H/2-V-.5)/F
A=np.arange(360)*math.pi/180

def camera(s,c,layout,condition,rng):
    r=s['rover']
    tilt=math.radians(c['tilt'])
    pitch=math.radians(20)
    north=math.cos(pitch)-Z*math.sin(pitch)
    vertical=math.sin(pitch)+Z*math.cos(pitch)
    depth=np.full(X.shape,1000.)
    hit=np.zeros(X.shape,np.uint16)
    local=np.zeros_like(X)
    for row in range(c['rows']):
        den=vertical-north*math.tan(tilt)
        d=(c['length']*math.sin(tilt)/2+(r['y']-row*c['pitch'])*math.tan(tilt))/np.where(abs(den)<1e-9,1e-9,den)
        x=r['x']+X*d
        y=(r['y']+north*d-row*c['pitch'])/math.cos(tilt)
        col=np.floor(x/(c['width']+.02))
        ok=(d>.05)&(d<depth)&(abs(y)<c['length']/2)&(col>=0)&(col<c['columns'])&(x%(c['width']+.02)<c['width'])
        depth[ok]=d[ok];hit[ok]=(1+row*c['columns']+col[ok]).astype(np.uint16);local[ok]=y[ok]
    ground=vertical<-.01
    g=-.6/np.minimum(-.01,vertical)
    floor=ground&(g<depth)
    depth[floor]=g[floor];hit[floor]=0
    sem=np.where(hit,2,np.where(floor,1,0)).astype('u1')
    light=max(0,math.sin(math.radians(condition.get('elevation',s['sun']['elevation']))))
    rgb=np.full((H,W,3),[118,179,224],float)
    rgb[floor]=[206,172,122]
    k=hit>0
    ix=hit[k].astype(int)-1
    sr=np.asarray([p['sr'] for p in s['panels']])[ix]
    xx=r['x']+X[k]*depth[k]
    lines=(xx%.19<.014)|(local[k]%.19<.014)
    cells=np.where(lines[:,None],[165.,180,197],[24.,57,95])
    dust=(1-sr)[:,None]*(1.2+.4*np.cos(xx[:,None]*13+local[k,None]*7))
    trans=np.array([p['trans'] for p in s['panels']])[ix,None]
    rgb[k]=((1-dust)*cells+dust*[193,156,111])*(.55+.45*trans)
    if condition.get('aligned'):
        rgb[k]+=220*np.exp(-((X[k]-.1)**2+(Z[k]+.18)**2)/.07)[:,None]
    if condition.get('landmarks'):
        for j in range(1,c['rows']):
            dist=j*c['pitch']-r['y']
            if dist<1:continue
            u=int(W/2+F*((j*1.71)%layout['span']-r['x'])/dist)
            cv2.rectangle(rgb,(u-4,60),(u+4,74),(60+30*j,90,28*j),-1)
    rgb=np.clip(rgb*(.03+light)+rng.normal(0,1.2,rgb.shape),0,255).astype('u1')
    temp=np.full((H,W),c['air'],float)
    temp[k]=np.array([p['temp'] for p in s['panels']])[ix]
    thermal=np.clip((temp+273.15+rng.normal(0,.05,temp.shape))*100,0,65535).astype('<u2')
    return dict(rgb=rgb,depth=np.where(depth<13,depth*5000,0).astype('<u2'),semantic=sem,instance=hit,thermal=thermal)

def lidar(r,c,layout,noise,rng):
    # Observer at 0.65 m. Intersect rays with support posts and tilted tables.
    a=A+r['yaw'];dx=np.cos(a);dy=np.sin(a)
    x,y=r['x'],r['y']
    scan=np.full(len(a),35.)
    cloud=[]
    for p in layout['panels']:
        vx=p['x']-x;vy=p['y']-y
        t=vx*dx+vy*dy
        q=.065**2-(vx*dy-vy*dx)**2
        scan=np.minimum(scan,np.where((t>0)&(q>=0),t-np.sqrt(np.maximum(0,q)),35.))
    slope=math.tan(math.radians(c['tilt']))
    for deg in [-12,-6,0,3,6,9,12,16,20,25,30]:
        dz=math.tan(math.radians(deg))
        d=np.where(scan*dz<.45,scan,35.)
        if dz<0:d=np.minimum(d,-.65/dz)
        for row in range(c['rows']):
            yc=row*c['pitch']
            z=layout['panels'][0]['z']
            t=(z-.65+(y-yc)*slope)/(dz-dy*slope+1e-12)
            valid=(t>.1)&(t<d)&(abs(y+t*dy-yc)<c['length']*math.cos(math.radians(c['tilt']))/2)&(x+t*dx>=0)&(x+t*dx<=layout['span'])
            d=np.where(valid,t,d)
        mask=d<35
        d=np.maximum(.05,d+rng.normal(0,noise,d.shape))
        cloud.append(np.stack([d*np.cos(A),d*np.sin(A),d*dz,np.ones_like(d)],1)[mask])
        if deg==0:flat=np.where(mask,d,np.inf).astype('<f4')
    return np.concatenate(cloud).astype('<f4'),flat

def sense(s,c,layout,idx,case):
    rng=np.random.default_rng([c['seed'],case.get('noise_seed',0),idx])
    r=s['rover']
    images=camera(s,c,layout,case,rng)
    points,scan=lidar(r,c,layout,case.get('noise',.02),rng)
    under=0<=r['x']<=layout['span'] and min(abs(r['y']-j*c['pitch']) for j in range(c['rows']))<c['length']*math.cos(math.radians(c['tilt']))/2
    gnss=None if under else [25.2+(r['y']+rng.normal(0,.3))/111320,55.3+(r['x']+rng.normal(0,.3))/(111320*math.cos(math.radians(25.2))),.65]
    imu=(rng.normal(0,.004,6)+[0,0,9.81,0,0,0]).tolist()
    odom=[r['x']*1.002+rng.normal(0,.003),r['y']*.999+rng.normal(0,.003),r['yaw']+rng.normal(0,.001)]
    channels=[]
    for p in s['panels']:
        v=41*(1-.003*(p['temp']-25)) if p['poa'] else 0.
        w=max(0,p['dc']*(1+rng.normal(0,.005)))
        channels.append([p['id'],v,w/v if v else 0.,w,p['poa'],p['temp']])
    for row in s['rows']:
        b=channels[row['row']*c['columns']:(row['row']+1)*c['columns']]
        v=sum(p[1] for p in b);w=sum(p[3] for p in b)
        channels.append(['string%03d'%row['row'],v,w/v if v else 0.,w,row['poa'],sum(p[5] for p in b)/len(b)])
    return images,points,scan,dict(gnss=gnss,imu=imu,odom=odom,channels=channels)
