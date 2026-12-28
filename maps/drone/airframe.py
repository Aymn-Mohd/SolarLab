"""Kestrel geometry. Shop dimensions in mm, exported vertices in metres."""
from dataclasses import dataclass, replace
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class Part:
    name: str
    group: str
    material: str
    points: np.ndarray
    faces: np.ndarray
    uv: np.ndarray | None
    normals: np.ndarray | None
    mass_kg: float


def _mat(color, roughness=.4, metallic=0., **kw):
    return dict(color=color, roughness=roughness, metallic=metallic, **kw)


MATERIALS = {
    'carbon': _mat((.045,.049,.054),.36,.28,texture='carbon',clearcoat=.25),
    'edge': _mat((.044,.049,.054),.46,.18),
    'alloy': _mat((.53,.55,.56),.32,.86),
    'gun': _mat((.085,.095,.11),.34,.78),
    'bell': _mat((.062,.067,.078),.24,.84,texture='motor'),
    'bronze': _mat((.44,.27,.125),.27,.83),
    'gold': _mat((.92,.55,.14),.27,.78),
    'copper': _mat((.92,.17,.036),.24,.78),
    'poly': _mat((.028,.031,.036),.37),
    'rubber': _mat((.013,.015,.018),.65),
    'strap': _mat((.032,.034,.04),.85,texture='strap'),
    'wrap': _mat((.038,.043,.053),.28,clearcoat=.32),
    'label': _mat((.05,.05,.05),.38,texture='label'),
    'blade': _mat((.112,.098,.079),.27,.18,clearcoat=.4),
    'pcb': _mat((.023,.065,.058),.44,texture='pcb'),
    'red': _mat((.56,.022,.012)),
    'amber': _mat((1.,.43,.018)),
    'ivory': _mat((.73,.72,.65)),
    'glass': _mat((.006,.009,.014),.28,.04),
    'lens': _mat((.014,.036,.065),.13,.61,clearcoat=.35),
    'iris': _mat((.002,.003,.005),.18),
}


def hubs(robot_cfg):
    d = robot_cfg.dimensions.arm_length_m / np.sqrt(2)
    return {key: (sx*d, sy*d, .028) for key,(sx,sy) in
            zip(robot_cfg.drive.rotors, [(1,1),(1,-1),(-1,1),(-1,-1)])}


def rz(deg):
    c,s = np.cos(np.radians(deg)),np.sin(np.radians(deg))
    return np.array([[c,-s,0],[s,c,0],[0,0,1]])


def ry(deg):
    return rz(deg)[[1,2,0]][:,[1,2,0]]


def unit(v):
    return v / np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12)


def loft(rings, loop=False):
    """Join CCW sections. End fans use the section centroid."""
    p=np.asarray(rings)
    m,n,_=p.shape
    a=np.arange(m*n if loop else (m-1)*n)
    b=a-a%n+(a+1)%n
    c,d=(b+n)%(m*n),(a+n)%(m*n)
    f=np.vstack((np.stack((a,b,c),1),np.stack((a,c,d),1)))
    v=p.reshape(-1,3)
    if not loop:
        v=np.vstack((v,p[0].mean(0),p[-1].mean(0)))
        i=np.arange(n)
        j=(i+1)%n
        f=np.vstack((f,np.stack((j,i,i*0+m*n),1),
                     np.stack((i+(m-1)*n,j+(m-1)*n,i*0+m*n+1),1)))
    return v,f.astype(np.int32)


def rect(w,h,r,z):
    r=min(r,w/2-.001,h/2-.001)
    a=np.radians(np.arange(4)[:,None]*90+np.linspace(0,90,13)).ravel()
    return np.stack((r*np.cos(a)+np.repeat([1,-1,-1,1],13)*(w/2-r),
                     r*np.sin(a)+np.repeat([1,1,-1,-1],13)*(h/2-r),a*0+z),1)


def box(size,r=1,b=.24,hole=None):
    w,h,t=size
    b=min(b,t*.4,r*.85,w*.22,h*.22)
    rings=[rect(w-2*q,h-2*q,r-q,z) for z,q in
           [(-t/2,b),(-t/2+b,0),(t/2-b,0),(t/2,b)]]
    if hole:
        x,y=hole
        rings.extend(rect(x+2*q,y+2*q,min(x,y)*.36+q,z) for z,q in
                     [(t/2,b),(t/2-b,0),(-t/2+b,0),(-t/2,b)])
    return loft(rings,bool(hole))


def lathe(profile,n=64,loop=False):
    a=np.arange(n)*2*np.pi/n
    return loft([np.stack((r*np.cos(a),r*np.sin(a),a*0+z),1)
                 for r,z in profile],loop)


def cyl(r,h,n=48,b=.15):
    b=min(b,r*.28,h*.35)
    return lathe([(r-b,-h/2),(r,-h/2+b),(r,h/2-b),(r-b,h/2)],n)


def pipe(path,r,n=12):
    p=np.asarray(path,float)
    if len(p)>2:
        end=np.vstack([p[0],p,p[-1]])
        a,b,c,d=[end[i:i+len(p)-1,None,:] for i in range(4)]
        t=np.arange(6)[None,:,None]/6
        p=np.vstack(((b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a)))).reshape(-1,3),p[-1]))
    tangent=unit(np.gradient(p,axis=0))
    u=np.eye(3)[np.argmin(abs(tangent[0]))]
    rings=[]
    theta=np.arange(n)[:,None]*2*np.pi/n
    for x,v in zip(p,tangent):
        u=unit(u-v*np.dot(u,v))
        rings.append(x+r*(np.cos(theta)*u+np.sin(theta)*np.cross(v,u)))
    return loft(rings)


def prop(radius,spin):
    # Local section coordinates are tangent and height. Leading edge rises
    # in the direction of travel. A cosine grid resolves the nose and tip.
    s=np.linspace(0,1,42)
    x=np.interp(s,[0,.15,.8,.95,1],[6,17,radius*.86,radius-1.6,radius-.24])
    a=np.arange(32)*2*np.pi/32
    rings=[]
    for u,d in zip(s,x):
        chord=np.interp(u,[0,.12,.36,.72,.92,.98,1],[6,13,19,16,11,5,1])
        angle=np.arctan2(16,d)
        y=.5*chord*np.cos(a)
        z=chord*(.064*np.sin(a)*(1+.38*spin*np.cos(a))+.04*np.sin(a)**2)
        rings.append(np.stack((a*0+d,y*np.cos(angle)-spin*z*np.sin(angle)-spin*6*u**3,
                               spin*y*np.sin(angle)+z*np.cos(angle)+1.8*u**4),1))
    return loft(rings)


def build(robot_cfg):
    parts=[]
    group='body'
    prefix=''
    origin=np.zeros(3)
    basis=np.eye(3)

    def add(name,mat,mesh,at=(0,0,0),rot=np.eye(3),grams=0):
        v,f=mesh
        uv=None
        if mat in ('carbon','strap','pcb','label'):
            axes=[0,2] if mat=='label' else [0,1]
            uv=v[:,axes]
            if mat in ('carbon','strap'):
                uv=uv/(10 if mat=='carbon' else 6)
            else:
                uv=(uv-uv.min(0))/np.ptp(uv,axis=0)
        if mat=='bell':
            uv=np.stack((np.arctan2(v[:,1],v[:,0])/(2*np.pi)+.5,
                         (v[:,2]-v[:,2].min())/np.ptp(v[:,2])),1)
        points=((v@rot.T+at)@basis.T+origin)*.001
        parts.append(Part(prefix+name,group,mat,points,f,uv,None,grams*.001))

    def screw(name,xyz,rot=np.eye(3),r=1.65):
        add(name,'gun',cyl(r,1.15,32,.32),xyz,rot,.16)
        add(name+'_socket','iris',cyl(r*.54,.06,6,.01),np.array(xyz)+rot[:,2]*.59,rot)

    arm=robot_cfg.dimensions.arm_length_m*1000
    for (key,hub),spin in zip(hubs(robot_cfg).items(),robot_cfg.drive.spin_dirs):
        prefix=key+'_'
        basis=rz(np.degrees(np.arctan2(hub[1],hub[0])))
        add('spar','carbon',box((arm-24,15,5),4,.62),(arm/2,0,2.5),grams=19)
        add('mount','carbon',box((35,33,5),14,.52,(8,8)),(arm,0,2.49),grams=5)
        for k in range(3):
            y=(k-1)*2.25
            add(f'phase{k}','poly',pipe([(31,y,13),(48,y,7),(67,y,6.1),
                (arm-28,y,6.1),(arm-18,y,7),(arm-12,y,9)],1.05))
        for k,x in enumerate([62,arm-42]):
            add(f'tie{k}','rubber',box((8.2,16.3,2.6),1.65,.17,(7.28,15.1)),(x,0,3.52),ry(90))
            add(f'latch{k}','poly',box((3.2,3,2.6),.5),(x,5.5,6.3))
        origin=np.array(hub)*1000
        add('base','gun',lathe([(12,-23),(14,-22),(14,-20),(11,-18),(8.5,-17),(8.5,-10.4)]),grams=17)
        for k in range(4):
            rot=rz(45+k*90)
            screw(f'bolt{k}',rot@[10,0,-28.56],ry(180),2.35)
        for k in range(12):
            rot=rz(k*30)
            add(f'stator{k}','edge',box((6.5,4.6,8),.7),rot@[10,0,-14],rot)
            for j in range(6):
                add(f'winding{k}_{j}','copper',box((7.7,5.15,1.18),2,.45),
                    rot@[10.4,0,-17.55+j*1.22],rot)
        group=key
        origin=np.zeros(3)
        basis=np.eye(3)
        prefix=''
        add('skirt','bell',lathe([(14.85,-15.6),(15.3,-15.2),(15.3,-9.2),(14.8,-8.7),
                                  (14.45,-8.7),(14.45,-15.6)],96,True),grams=19)
        add('rim','bronze',lathe([(15,-10),(15.39,-9.85),(15.39,-9.35),(15,-9.3)],96,True))
        add('crown','gun',lathe([(5,-10),(7,-9),(7,-6),(6,-5),(5,-3)]))
        for k in range(8):
            rot=rz(k*45)
            add(f'spoke{k}','gun',box((9.4,3.45,1.55),1.45,.36),
                rot@[10.4,0,-7.6],rot@ry(17))
        add('shaft','alloy',cyl(2.5,11),(0,0,1.5))
        add('hub','blade',cyl(8,6,64,.68),grams=2)
        for k in range(3):
            add(f'blade{k}','blade',prop(robot_cfg.dimensions.rotor_radius_m*1000,spin),
                rot=rz(k*120+spin*12),grams=1.8)
        add('washer','bronze',cyl(5.3,.75),(0,0,3.375))
        add('nut','gun',cyl(4.6,3.35,6,.48),(0,0,5.42),grams=1.6)
        add('nyloc','rubber',cyl(3.53,1),(0,0,7.42))
        add('stud','alloy',cyl(2.4,1.6),(0,0,7.5))
        group='body'
        origin=np.zeros(3)
    basis=np.eye(3)
    # Twin decks and isolators
    for prefix,z in [('lower_',-1.5),('upper_',23.5)]:
        add('plate','carbon',box((164,53,3),10,.46,(127,23)),(0,0,z),grams=26)
        for i,x in enumerate([-42,0,42]):
            add(f'web{i}','carbon',box((19,25,2.94),2,.3,(9,14)),(x,0,z))
        for x in [-71,-30,30,63]:
            for y in [-20,20]:
                screw(f'bolt{x+80}_{y+20}',(x,y,z+np.sign(z)*2.06),ry(180 if z<0 else 0),2.35)
    prefix=''
    for x in [-71,-30,30,63]:
        for y in [-20,20]:
            add(f'post{x+80}_{y+20}','bronze',cyl(2.75,22,6),(x,y,11),grams=1.6)
    for i,(x,y) in enumerate(( (x,y) for x in [-54,54] for y in [-20,20])):
        prefix=f'leg{i}_'
        foot=(x*1.18,y*1.8,-52)
        add('socket','gun',cyl(5,6),(x,y,-6))
        add('strut','edge',pipe([(x,y,-7),foot],2.6,24),grams=6)
        add('boot','rubber',lathe([(4.2,-5),(5,-4),(5,0),(3.8,4),(3.6,5)]),foot,grams=2)
    prefix=''
    for i,z in enumerate([7,16]):
        prefix=['esc_','fc_'][i]
        add('board','pcb',box((42,40,1.6),2),(0,0,z),grams=16)
        for j in range(4):
            x,y=rz(90*j)[:2,:2]@[16,16]
            add(f'damper{j}','rubber',cyl(2.6,7.4),(x,y,z-4.5))
            add(f'pin{j}','gold',cyl(1.6,2),(x,y,z+1))
        add('chip','poly',box((11,11,1.65),.5),(0,0,z+1.6),rz(45))
        for j in range(10):
            for k in [-1,1]:
                add(f'pad{j}_{k+1}','gold',box((2.15,3,.4),.3),((j-4.5)*3,k*18,z+.94))
                add(f'fet{j}_{k+1}','gun',box((2.3,4,1.6),.32),((j-4.5)*3,k*11,z+1.56))
        add('port','alloy',box((9,7,3.8),1),(0,-19,z+2.6))
        add('insert','iris',box((7,.6,2),.25),(0,-22.4,z+2.6))
    prefix=''
    for k in [-1,1]:
        for x in [-1,1]:
            add(f'loom{x+1}_{k+1}','poly',pipe([(x*14,k*18,8),(x*21,k*22,12),
                (x*26,k*26,11),(x*34,k*34,7)],2.3))
    # Pack, protective sleeves and hook-and-loop belts
    for k in [-1,1]:
        add(f'wrap_seam{k+1}','poly',box((87,1.4,.48),.5,.13),(0,k*15,73.95))
        for j in range(5):
            add(f'crease{k+1}_{j}','wrap',box((.88,32,.68),.4,.2),
                (k*45.92,0,36+j*7.45),ry(0))
    add('pad','rubber',box((95,40,3),4,.65),(0,0,26.5))
    add('battery','wrap',box((91,39,46),4,3.25),(0,0,51),grams=241)
    for k in [-1,1]:
        add(f'fold{k+1}','poly',box((44,36,2),4,.65),(k*45,0,51),ry(90))
        add(f'label{k+1}','label',box((44,.28,32),.12,.06),(0,k*19.57,51),rz(180 if k==1 else 0))
        add(f'belt{k+1}','strap',box((54.2,42,12),4.6,.3,(52,39.6)),(k*30,0,48.5),ry(90))
        add(f'buckle{k+1}','gun',box((16,8,2),1,.32,(12.5,4)),(k*30,7,75.7))
        add(f'tail{k+1}','strap',box((12,21,1.25),2),(k*30,-4,75.9))
        y=4*k
        add(f'power{k+1}','red' if k==1 else 'poly',pipe([(-44,y,60),(-63,y,59),
            (-78,y,48),(-84,y,34)],2.45,20))
        add(f'feed{k+1}','red' if k==1 else 'poly',pipe([(-84,y,18),(-77,y,11),
            (-58,y,13),(-34,y,12),(-20,y,8.8)],2.45,20))
        add(f'antenna{k+1}','poly',pipe([(-55,k*14,10),(-79,k*22,9),(-124,k*41,11)],1.25))
        add(f'dipole{k+1}','rubber',pipe([(-109,k*35,10),(-135,k*46,12)],2.2))
    add('xt60','amber',box((11,17,18),2,.8),(-84,0,26),grams=12)
    add('collar','poly',box((12,18,3),2),(-84,0,24))
    for j in range(7):
        add(f'balance{j}','red' if j==0 else 'poly',pipe([(-45,9+j,50),(-57,10+j,44),
            (-65,11+j,37),(-60,12+j,29)],.54))
    add('plug','ivory',box((9,11,5),.7),(-57,15,28))
    add('balance_socket','poly',box((10,12,2),.8),(-57,15,25.8))
    for k in [-1,1]:
        add(f'rx_mount{k+1}','rubber',cyl(2.8,8),(-57,k*14,4))
        add(f'jack{k+1}','gold',cyl(2.2,1.3),(-55,k*14,10.5))
    add('receiver','pcb',box((27,35,2),2),(-55,0,9),grams=9)
    # Companion computer and finned heat spreader
    add('computer','pcb',box((50,41,2),3),(-36,0,-10),grams=35)
    for i in range(4):
        x,y=rz(i*90)[:2,:2]@[17,17]
        add(f'spacer{i}','gun',cyl(2.4,6),(-36+x,y,-6))
    add('sink','gun',box((42,34,5),2,.65),(-36,0,-13.5),grams=32)
    for j in range(13):
        add(f'fin{j}','gun',box((40,1.3,9),.55),(-36,(j-6)*2.6,-20))
    for i,(name,sensor) in enumerate([('OV9281',robot_cfg.sensors.downward_camera),
                                        ('TF_Luna',robot_cfg.sensors.altimeter)]):
        origin=np.array(sensor.xyz)*1000
        add(name+'_bracket','gun',box((20,31,-origin[2]-18),2,.65,(14,24)),(0,0,(-origin[2]+12)/2))
        add(name+'_board','pcb',box((23,32,2),1.5),(0,0,14))
        add(name+'_case','poly',box((21,29,11),2,.6),(0,0,7.5),grams=14)
        for j,y in enumerate([0] if i==0 else [-6,6]):
            add(name+f'_barrel{j}','gun',cyl(5.7,2),(0,y,1.2))
            add(name+f'_optic{j}','lens',cyl(4.3,.42),(0,y,.02))
        add(name,'glass',cyl(2,.52),(0,0,0))
    origin=np.zeros(3)
    add('data_lead','poly',pipe([(84,0,1),(81,0,-5),(68,-12,-8),
                                 (46,-19,-8),(18,-19,-8),(-22,-19,-10)],1.55))
    origin=np.asarray(robot_cfg.sensors.camera.xyz)*1000
    basis=ry(-robot_cfg.sensors.camera.pitch_deg)
    add('D455_jack','gun',box((6,12,7),1.2),(-27,0,0))
    add('D455_shell','alloy',box((24,124,24),11.8,1.3),(-14,0,0),ry(90),92)
    add('D455_glass','glass',box((21.5,121,1.55),10.6,.48),(-1.25,0,0),ry(90))
    for j,y in enumerate([-47,-15,0,15,47]):
        r=[4.4,3.6,5.2,2.5,4.4][j]
        add(f'bezel{j}','gun',cyl(r+.8,.44),(-.32,y,0),ry(90))
        add(f'optic{j}','lens',cyl(r,.18),(-.07,y,0),ry(90))
        add('D455' if y==0 else f'pupil{j}','iris',cyl(.58*r,.12),(0,y,0),ry(90))
        add(f'coating{j}','lens',lathe([(.43*r,.04),(.4*r,.16),(.31*r,.28),(.19*r,.36),(.08*r,.39)]),(0,y,0),ry(90))
        add(f'ring{j}','edge',lathe([(.74*r,.015),(.75*r,.06),(.68*r,.09),(.64*r,.015)],64,True),(0,y,0),ry(90))
    for k in [-1,1]:
        screw(f'face{k+1}',(-.94,k*56,0),ry(90),1.32)
        add(f'hinge{k+1}','gun',box((12,8,16),2),(-27,k*18,0))
        add(f'yoke{k+1}','carbon',box((14,32,5),2,.45,(7,17)),(-36,k*18,2),ry(-25)@rz(-90)@ry(90)@rz(90))
    # Top-mounted 360-degree lidar. Its dark window surrounds the scan origin.
    basis=np.eye(3)
    lidar=getattr(robot_cfg.sensors,'lidar',None)
    origin=np.array(getattr(lidar,'xyz',(0.,0.,.115)))*1000
    prefix='lidar_'
    deck=25-origin[2]
    add('bridge','carbon',box((46,55,3),4,.44,(32,32)),(0,0,-35.5),grams=6)
    for x in (-18,18):
        for y in (-24,24):
            tag=f'{x+18}_{y+24}'
            add('pillar'+tag,'gun',cyl(2.25,-37-deck,24),
                (x,y,(deck-37)/2),grams=2)
            screw('fastener'+tag,(x,y,deck-3.55),ry(180))
    add('base','gun',box((65,65,15),12,1.6),(0,0,-26.5),grams=145)
    add('shoulder','poly',box((64,64,7),13,1.4),(0,0,-15.5))
    add('seal','rubber',cyl(30.8,2,96),(0,0,-11.5))
    add('bezel','alloy',cyl(30,.95,96),(0,0,-10.3))
    add('window','glass',lathe([(29.6,-10),(29.9,-9),(29.9,3),
        (29.3,8),(27.7,13),(25.1,17),(21.8,20.4),(17.4,23),
        (12,24.8),(6,25.7),(2,26)],128))
    add('optical_center','lens',cyl(5,4))
    for i in range(4):
        rot=rz(90*i)
        screw(f'cap{i}',rot@[23,23,-11.45],r=2)
        for j in range(4):
            add(f'groove{i}_{j}','rubber',box((.6,33,.85),.25,.1),
                rot@[32.35,0,-30+2.45*j],rot)
    add('socket','gun',cyl(4,5),(-34,0,-25),ry(90))
    add('lead','poly',pipe([(-36,0,-25),(-49,0,-29),(-54,-18,-38),
                            (-51,-24,-60),(-46,-23,deck)],1.55))
    # Component estimates in grams. Distribute unitemised hardware and loom
    # mass proportionally, matching the dynamics model's all-up mass.
    scale=robot_cfg.mass_kg/sum(p.mass_kg for p in parts)
    return [replace(p,mass_kg=p.mass_kg*scale) for p in parts]


def write_textures(folder):
    folder=Path(folder).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    paths={}

    def save(key,im):
        paths[key]=folder/(key+'.png')
        im.save(paths[key])

    y,x=np.indices((1024,1024))
    u,v=(x+y)/128,(x-y)/128
    warp=((np.floor(u)+np.floor(v))%4)<2
    strand=np.where(warp,u,v)
    value=39+19*np.sin(np.pi*(strand%1))+5*np.sin(64*np.pi*strand)+warp*10
    save('carbon',Image.fromarray(value.astype('uint8')).convert('RGB'))
    save('strap',Image.fromarray((41+8*np.sin(x*np.pi/8)*np.cos(y*np.pi/6)).astype('uint8')).convert('RGB'))
    im=Image.new('RGB',(1024,1024),'#163437')
    draw=ImageDraw.Draw(im)
    for i in range(32):
        t=i*28
        draw.line([(0,t),(t,t),(t+100,t+100),(1024,t+100)],'#44615a',5)
        draw.ellipse((t-9,t-9,t+9,t+9),fill='#c19853')
    save('pcb',im)

    def lettering(draw,x,y,s,size,color):
        try:
            font=ImageFont.truetype('DejaVuSans-Bold.ttf',size)
        except OSError:
            try:
                font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf',size)
            except OSError:
                font=ImageFont.load_default()
        draw.text((x,y),s,font=font,fill=color)

    im=Image.new('RGB',(2048,192),'#41444b')
    draw=ImageDraw.Draw(im)
    for i in range(0,2048,512):
        lettering(draw,i+22,36,'2807',92,'#e3e3df')
        lettering(draw,i+299,67,'1300 KV',35,'#daa768')
    save('motor',im)
    im=Image.new('RGB',(1408,1024),'#20232a')
    draw=ImageDraw.Draw(im)
    draw.rectangle((35,45,1370,63),fill='#f7a628')
    lettering(draw,45,90,'6S   LiPo',148,'#f7a628')
    lettering(draw,40,280,'1400',295,'white')
    lettering(draw,1000,460,'mAh',115,'white')
    lettering(draw,50,675,'22.2 V    /    31.1 Wh',90,'#eeeeea')
    lettering(draw,53,860,'HIGH DISCHARGE     •     6S1P',57,'#a6abb3')
    save('label',im)
    return paths


def _normals(part):
    if part.normals is not None:
        return part.normals[part.faces].reshape(-1,3)
    a,b,c=part.points[part.faces].transpose(1,0,2)
    normal=unit(np.cross(b-a,c-a))
    avg=np.zeros_like(part.points)
    for i in range(3):
        corners=(a,b,c)
        u=unit(corners[(i+1)%3]-corners[i])
        v=unit(corners[(i+2)%3]-corners[i])
        angle=np.arccos(np.clip((u*v).sum(1),-1,1))
        np.add.at(avg,part.faces[:,i],normal*angle[:,None])
    avg=unit(avg)[part.faces]
    face=normal[:,None,:]
    smooth=(avg*face).sum(2,keepdims=True)>.88
    # Keep the large planar faces flat beside their shallow chamfers.
    if part.name in ('D455_shell','D455_glass','battery'):
        flat=np.abs(normal@normal[-1])>.99999
        smooth[flat]=False
    return np.where(smooth,avg,face).reshape(-1,3)


def spawn(stage,root,robot_cfg,texture_dir):
    from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt
    root=str(root).rstrip('/')
    textures=write_textures(texture_dir)
    materials={}
    T=Sdf.ValueTypeNames
    for key,spec in MATERIALS.items():
        path=root+'/Looks/'+key
        material=UsdShade.Material.Define(stage,path)
        shader=UsdShade.Shader.Define(stage,path+'/Surface')
        shader.CreateIdAttr('UsdPreviewSurface')
        color=shader.CreateInput('diffuseColor',T.Color3f)
        color.Set(Gf.Vec3f(*spec['color']))
        for prop in ['roughness','metallic','clearcoat','opacity']:
            if prop in spec:
                shader.CreateInput(prop,T.Float).Set(spec[prop])
        if 'texture' in spec:
            reader=UsdShade.Shader.Define(stage,path+'/Reader')
            reader.CreateIdAttr('UsdPrimvarReader_float2')
            reader.CreateInput('varname',T.Token).Set('st')
            tex=UsdShade.Shader.Define(stage,path+'/Map')
            tex.CreateIdAttr('UsdUVTexture')
            tex.CreateInput('file',T.Asset).Set(Sdf.AssetPath(str(textures[spec['texture']])))
            tex.CreateInput('sourceColorSpace',T.Token).Set('sRGB')
            for axis in ['S','T']:
                tex.CreateInput('wrap'+axis,T.Token).Set('repeat')
            tex.CreateInput('st',T.Float2).ConnectToSource(reader.CreateOutput('result',T.Float2))
            color.ConnectToSource(tex.CreateOutput('rgb',T.Float3))
        material.CreateSurfaceOutput().ConnectToSource(shader.CreateOutput('surface',T.Token))
        materials[key]=material
    ops={}
    for key,xyz in hubs(robot_cfg).items():
        node=UsdGeom.Xform.Define(stage,root+'/'+key)
        node.AddTranslateOp().Set(Gf.Vec3d(*xyz))
        ops[key]=node.AddRotateZOp()
        ops[key].Set(0.)
    for p in build(robot_cfg):
        mesh=UsdGeom.Mesh.Define(stage,root+'/'+p.group+'/'+p.name)
        mesh.CreateSubdivisionSchemeAttr('none')
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(p.points.astype('f')))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(p.faces),3,'i')))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(p.faces.ravel()))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(_normals(p).astype('f')))
        mesh.SetNormalsInterpolation('faceVarying')
        if p.uv is not None:
            uv=p.uv[p.faces].copy()
            if p.material in ('carbon','pcb','strap'):
                # Project vertical cut edges separately, avoiding streaks from
                # extending the deck's planar weave through the laminate.
                a,b,c=p.points[p.faces].transpose(1,0,2)
                axis=np.argmax(abs(np.cross(b-a,c-a)),axis=1)
                for k in (0,1):
                    mask=axis==k
                    uv[mask]=p.points[p.faces[mask]][:,:,[1-k,2]]*100
            if p.material=='bell':
                seam=np.ptp(uv[:,:,0],axis=1)>.5
                uv[:,:,0]+=seam[:,None] & (uv[:,:,0]<.5)
            st=UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st',T.TexCoord2fArray,'faceVarying')
            st.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1,2).astype('f')))
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(materials[p.material])
    return ops
