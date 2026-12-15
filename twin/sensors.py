"""Small analytic sensor backend for software tests. All coordinates ENU metres."""
from functools import lru_cache
import math
import cv2
import numpy as np

W,H,F=128,96,64.
V,U=np.mgrid[:H,:W]
X=(U+.5-W/2)/F
Z=(H/2-V-.5)/F
A=np.arange(360)*math.pi/180
_PITCH=math.radians(20)
_NORTH=math.cos(_PITCH)-Z*math.sin(_PITCH)
_VERTICAL=math.sin(_PITCH)+Z*math.cos(_PITCH)
_GROUND=_VERTICAL<-.01
_GROUND_DIST=-.6/np.minimum(-.01,_VERTICAL)
_GLARE=220*np.exp(-((X-.1)**2+(Z+.18)**2)/.07)
_SKY_RGB=np.array([118.,179.,224.])
_FLOOR_RGB=np.array([206.,172.,122.])
_LINE_RGB=np.array([165.,180.,197.])
_CELL_RGB=np.array([24.,57.,95.])
_DUST_RGB=np.array([193.,156.,111.])
_COS_A=np.cos(A)
_SIN_A=np.sin(A)
_LIDAR_DZ=tuple((deg,math.tan(math.radians(deg))) for deg in (-12,-6,0,3,6,9,12,16,20,25,30))
_LIDAR_ONES=np.ones(len(A))
_COS_LAT_252=111320*math.cos(math.radians(25.2))
_IMU_GRAVITY=np.array([0.,0.,9.81,0.,0.,0.])

@lru_cache(maxsize=16)
def _camera_tilt(tilt_deg):
    tilt=math.radians(tilt_deg)
    tan_t=math.tan(tilt)
    den=_VERTICAL-_NORTH*tan_t
    return math.sin(tilt),math.cos(tilt),tan_t,np.where(abs(den)<1e-9,1e-9,den)

def camera(s,c,layout,condition,rng):
    r=s['rover']
    rx,ry=r['x'],r['y']
    sin_t,cos_t,tan_t,den=_camera_tilt(c['tilt'])
    depth=np.full(X.shape,1000.)
    hit=np.zeros(X.shape,np.uint16)
    local=np.zeros_like(X)
    width=c['width'];step_w=width+.02;half_len=c['length']/2
    half_len_sin=c['length']*sin_t/2;pitch=c['pitch'];cols=c['columns']
    depth_flat=depth.ravel();hit_flat=hit.ravel();local_flat=local.ravel()
    for row in range(c['rows']):
        d=(half_len_sin+(ry-row*pitch)*tan_t)/den
        m=(d>.05)&(d<depth)
        if not m.any():continue
        dm=d[m]
        x=rx+X[m]*dm
        y=(ry+_NORTH[m]*dm-row*pitch)/cos_t
        col=np.floor(x/step_w)
        sub=(np.abs(y)<half_len)&(col>=0)&(col<cols)&(x%step_w<width)
        if sub.any():
            idx=np.flatnonzero(m)[sub]
            depth_flat[idx]=dm[sub]
            hit_flat[idx]=(1+row*cols+col[sub]).astype(np.uint16)
            local_flat[idx]=y[sub]
    floor=_GROUND&(_GROUND_DIST<depth)
    depth[floor]=_GROUND_DIST[floor];hit[floor]=0
    if 'terrain' in layout:
        from .terrain import rays
        depth,hit,local,floor=rays(c,r,layout,X,_NORTH,_VERTICAL,.6,13.)
    sem=np.where(hit,2,np.where(floor,1,0)).astype('u1')
    light=max(0,math.sin(math.radians(condition.get('elevation',s['sun']['elevation']))))
    rgb=np.empty((H,W,3),float)
    rgb[:]=_SKY_RGB
    rgb[floor]=_FLOOR_RGB
    k=hit>0
    has_hit=bool(k.any())
    if has_hit:
        ix=hit[k].astype(int)-1
        panels=s['panels']
        sr=np.fromiter((p['sr'] for p in panels),float,len(panels))[ix]
        xx=rx+X[k]*depth[k]
        loc_k=local[k]
        lines=(xx%.19<.014)|(loc_k%.19<.014)
        cells=np.where(lines[:,None],_LINE_RGB,_CELL_RGB)
        dust=(1-sr)[:,None]*(1.2+.4*np.cos(xx[:,None]*13+loc_k[:,None]*7))
        trans=np.fromiter((p['trans'] for p in panels),float,len(panels))[ix,None]
        rgb[k]=((1-dust)*cells+dust*_DUST_RGB)*(.55+.45*trans)
        if condition.get('aligned'):
            rgb[k]+=_GLARE[k,None]
    if condition.get('landmarks'):
        span=layout['span']
        for j in range(1,c['rows']):
            dist=j*pitch-ry
            if dist<1:continue
            u=int(W/2+F*((j*1.71)%span-rx)/dist)
            cv2.rectangle(rgb,(u-4,60),(u+4,74),(60+30*j,90,28*j),-1)
    if 'surface' in s:
        e=s['surface'];wet=e['wet']
        rgb[floor]*=1-.32*wet
        if has_hit:
            mud=np.asarray(e['mud'])[ix//cols]
            edge=np.clip(.5-loc_k/c['length'],0,1)
            wind=np.sin(np.deg2rad(e['bearing']))
            streak=np.abs(np.sin(xx*38+loc_k*wind))**24
            tint=np.clip((1-sr)*(.5*edge+.4*wind*(xx%step_w/step_w-.5))+mud*streak,0,1)
            rgb[k]=rgb[k]*(1-tint[:,None])+_DUST_RGB*tint[:,None]
            rgb[k]+=wet*(streak[:,None]*26+7+28*(np.sin(xx*109+loc_k*21)[:,None]>.95))
        haze=np.exp(-np.minimum(depth,40)*(.002*e['turbidity']+.052*e['airborne']))
        rgb=rgb*haze[...,None]+np.array([212,196,166])*(1-haze[...,None])
        rg=np.random.default_rng([c['seed'],int(s['t']*1000),611])
        for x,y in rg.integers([0,0],[W,H],size=(int(e['rain']*3),2)):
            cv2.line(rgb,(x,y),(x+int(e['wind']*math.sin(math.radians(e['bearing']))/3),y+4),(184,190,201),1)
    rgb=np.clip(rgb*(.03+light)+rng.normal(0,1.2,rgb.shape),0,255).astype('u1')
    temp=np.full((H,W),c['air'],float)
    if has_hit:
        temp[k]=np.fromiter((p['temp'] for p in panels),float,len(panels))[ix]
    thermal=np.clip((temp+273.15+rng.normal(0,.05,temp.shape))*100,0,65535).astype('<u2')
    return dict(rgb=rgb,depth=np.where(depth<13,depth*5000,0).astype('<u2'),semantic=sem,instance=hit,thermal=thermal)

def lidar(r,c,layout,noise,rng):
    # Observer at 0.65 m. Intersect rays with support posts and tilted tables.
    if 'terrain' in layout:
        from .terrain import cloud
        return cloud(r,c,layout,noise,rng,A,_LIDAR_DZ)
    a=A+r['yaw'];dx=np.cos(a);dy=np.sin(a)
    x,y=r['x'],r['y']
    panels=layout['panels']
    if panels:
        px=np.fromiter((p['x'] for p in panels),float,len(panels))[:,None]-x
        py=np.fromiter((p['y'] for p in panels),float,len(panels))[:,None]-y
        t=px*dx+py*dy
        q=.065**2-(px*dy-py*dx)**2
        scan=np.minimum(35.,np.where((t>0)&(q>=0),t-np.sqrt(np.maximum(0.,q)),35.).min(axis=0))
    else:
        scan=np.full(len(a),35.)
    cloud=[]
    tilt_rad=math.radians(c['tilt'])
    slope=math.tan(tilt_rad)
    rows=c['rows']
    if rows:
        half_proj=c['length']*math.cos(tilt_rad)/2
        z0=panels[0]['z']-.65
        span=layout['span']
        yc=np.arange(rows,dtype=float)[:,None]*c['pitch']
        num=z0+(y-yc)*slope
        dy_slope=dy*slope
    for deg,dz in _LIDAR_DZ:
        d=np.where(scan*dz<.45,scan,35.)
        if dz<0:d=np.minimum(d,-.65/dz)
        if rows:
            t=num/(dz-dy_slope+1e-12)
            xt=x+t*dx
            valid=(t>.1)&(t<d)&(np.abs(y+t*dy-yc)<half_proj)&(xt>=0)&(xt<=span)
            if valid.any():
                d=np.minimum(d,np.where(valid,t,35.).min(axis=0))
        mask=d<35
        d=np.maximum(.05,d+rng.normal(0,noise,d.shape))
        dm=d[mask]
        cloud.append(np.column_stack((dm*_COS_A[mask],dm*_SIN_A[mask],dm*dz,_LIDAR_ONES[:len(dm)])))
        if deg==0:flat=np.where(mask,d,np.inf).astype('<f4')
    return np.concatenate(cloud).astype('<f4'),flat

def sense(s,c,layout,idx,case):
    rng=np.random.default_rng([c['seed'],case.get('noise_seed',0),idx])
    r=s['rover']
    images=camera(s,c,layout,case,rng)
    points,scan=lidar(r,c,layout,case.get('noise',.02),rng)
    under=0<=r['x']<=layout['span'] and min(abs(r['y']-j*c['pitch']) for j in range(c['rows']))<c['length']*math.cos(math.radians(c['tilt']))/2
    gnss=None if under else [25.2+(r['y']+rng.normal(0,.3))/111320,55.3+(r['x']+rng.normal(0,.3))/_COS_LAT_252,.65]
    imu=(rng.normal(0,.004,6)+_IMU_GRAVITY).tolist()
    if 'terrain' in layout:
        b,g=r['pitch'],r['roll']
        imu[0]+=9.81*math.sin(b);imu[1]+=9.81*math.cos(b)*math.sin(g);imu[2]+=9.81*(math.cos(b)*math.cos(g)-1)
        if gnss:gnss[2]+=r['z']
    odom=[r['x']*1.002+rng.normal(0,.003),r['y']*.999+rng.normal(0,.003),r['yaw']+rng.normal(0,.001)]
    channels=[]
    for p in s['panels']:
        v=41*(1-.003*(p['temp']-25)) if p['poa'] else 0.
        w=max(0,p['dc']*(1+rng.normal(0,.005)))
        channels.append([p['id'],v,w/v if v else 0.,w,p['poa'],p['temp']])
    cols=c['columns']
    for row in s['rows']:
        b=channels[row['row']*cols:(row['row']+1)*cols]
        v=sum(p[1] for p in b);w=sum(p[3] for p in b)
        channels.append(['string%03d'%row['row'],v,w/v if v else 0.,w,row['poa'],sum(p[5] for p in b)/len(b)])
    return images,points,scan,dict(gnss=gnss,imu=imu,odom=odom,channels=channels)
