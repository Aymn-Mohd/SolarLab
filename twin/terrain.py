"""Opt-in ENU height-field intersections. Coordinates and phases follow studio/surface.js."""
import math
import numpy as np

def height(c,x,y):
    p=c['terrainSeed']*.731
    return (.01*(c['grade']*x+c['cross']*y)+c['rollHeight']*np.sin(.63*x+p)*np.cos(.47*y-p)
            +c['rough']*np.sin(3.1*x+p)*np.cos(2.8*y+p)
            -c['rut']*np.exp(-((np.abs(y-c['pitch']*(np.floor(y/c['pitch'])+.5))-.245)/.12)**2))

def quat(r):
    # yaw, nose up, left up, ENU FLU
    a,b,c=r['yaw']/2,-r['pitch']/2,r['roll']/2
    A,B,C=map(math.cos,(a,b,c));x,y,z=map(math.sin,(a,b,c))
    return [A*B*z-x*y*C,A*y*C+x*B*z,x*B*C-A*y*z,A*B*C+x*y*z]

def rays(c,r,l,dx,dy,dz,h,limit,posts=False):
    x,y,z=r['x'],r['y'],r['z']+h
    dx,dy,dz=np.broadcast_arrays(dx,dy,dz)
    # Bracket the first ground crossing then refine with bisection.
    d=np.full(dx.shape,limit+1.)
    active=np.ones(d.shape,bool)
    for end in np.arange(.1,limit+.01,.1):
        m=active&(z+dz*end<=height(c,x+dx*end,y+dy*end))
        d[m]=end;active[m]=False
        if not active.any():break
    lo=d-.1;hi=d.copy()
    for _ in range(12):
        mid=(lo+hi)*.5
        m=z+dz*mid<=height(c,x+dx*mid,y+dy*mid)
        hi[m]=mid[m];lo[~m]=mid[~m]
    d[~active]=hi[~active]
    ground=~active
    hit=np.zeros(dx.shape,'u2');local=np.zeros_like(dx)
    tilt=math.radians(c['tilt']);s=math.tan(tilt)
    for i,p in enumerate(l['panels']):
        t=(p['z']-z+(y-p['y'])*s)/(dz-dy*s+1e-12)
        v=(y+dy*t-p['y'])/math.cos(tilt)
        m=(t>.05)&(t<d)&(abs(x+dx*t-p['x'])<=c['width']/2)&(abs(v)<=c['length']/2)
        d[m]=t[m];hit[m]=i+1;local[m]=v[m];ground[m]=False
        if posts:
            a=(p['x']-x)/(dx+1e-12);b=(p['y']-y)/(dy+1e-12)
            u=.036/abs(dx+1e-12);w=.036/abs(dy+1e-12)
            t=np.maximum(a-u,b-w)
            m=(t>.05)&(t<d)&(t<=np.minimum(a+u,b+w))&(z+dz*t<=p['z'])&(z+dz*t>=p['base'])
            d[m]=t[m];ground[m]=False;hit[m]=0
    return d,hit,local,ground

def cloud(r,c,l,noise,rng,A,rings):
    # Body-attached lidar. Return coordinates in the tilted sensor frame.
    a,b,g=r['yaw'],-r['pitch'],r['roll']
    X,Y=np.cos(A),np.sin(A)
    Z=np.array([v for _,v in rings])[:,None]
    y=Y*np.cos(g)-Z*np.sin(g);z=Y*np.sin(g)+Z*np.cos(g)
    x=X*np.cos(b)+z*np.sin(b);z=z*np.cos(b)-X*np.sin(b)
    # The 0.65 m lidar offset is expressed in body FLU, not world vertical.
    off=.65*np.cos(g)*np.sin(b);lat=-.65*np.sin(g)
    mount=dict(r,x=r['x']+off*np.cos(a)-lat*np.sin(a),y=r['y']+off*np.sin(a)+lat*np.cos(a))
    d,*_=rays(c,mount,l,x*np.cos(a)-y*np.sin(a),x*np.sin(a)+y*np.cos(a),z,.65*np.cos(b)*np.cos(g),35.,True)
    mask=d<35
    d=np.maximum(.05,d+rng.normal(0,noise,d.shape))
    scan=np.where(mask[2],d[2],np.inf).astype('<f4')
    return np.stack([d*X,d*Y,d*Z,np.ones_like(d)],axis=-1)[mask].astype('<f4'),scan

def collision(path,c,l):
    """Write the ENU triangle mesh and sampled unit normals for external collision adapters."""
    nx=int(np.ceil((l['span']+40)*7));ny=int(np.ceil((l['depth']+40)*7))
    x=np.linspace(-20,l['span']+20,nx+1)
    y=np.linspace(-20,l['depth']+20,ny+1)
    z=height(c,x[None,:],y[:,None])
    gy,gx=np.gradient(z,y,x)
    norms=np.stack([-gx,-gy,np.ones_like(z)],axis=-1)
    norms/=np.linalg.norm(norms,axis=-1,keepdims=True)
    temp=path.with_suffix('.part')
    with temp.open('w') as f:
        print('# SolarLab ENU metres, Z up. Static terrain only.',file=f)
        for j,Y in enumerate(y):
            for i,X in enumerate(x):
                print('v %.6f %.6f %.6f'%(X,Y,z[j,i]),file=f)
                print('vn %.6f %.6f %.6f'%tuple(norms[j,i]),file=f)
        for j in range(ny):
            for i in range(nx):
                a=j*(nx+1)+i+1;b=a+1;d=a+nx+1;e=d+1
                print(f'f {a}//{a} {b}//{b} {e}//{e}\nf {a}//{a} {e}//{e} {d}//{d}',file=f)
    temp.replace(path)
