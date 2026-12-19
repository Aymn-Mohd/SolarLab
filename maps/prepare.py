"""Build a fresh Maps release (default profile maps-rc4) from a verified conversion (--src, data/maps/rc3 else v6), never edit the survey."""
from pathlib import Path
import hashlib, json, shutil, sys, yaml
import numpy as np
from pxr import Usd,UsdGeom as U,UsdPhysics as P,Gf
from .route import repair
from .farm import CELL
from v88.site import Site

def solids(stage,site):
    def box(c,size,yaw=0,tilt=0):
        nonlocal n
        n+=1
        b=U.Cube.Define(stage,f'/World/Contact/box{n}')
        b.CreateSizeAttr(1);b.AddTranslateOp().Set(Gf.Vec3d(*map(float,c)))
        b.AddRotateXYZOp().Set((tilt,0,yaw));b.AddScaleOp().Set(tuple(size))
        b.CreateVisibilityAttr('invisible')
        P.CollisionAPI.Apply(b.GetPrim())
    n=0
    assert site.layout['terrain']=='flat'
    x,y,X,Y=site.layout['bounds']
    box([(x+X)/2,(y+Y)/2,-.5],[X-x,Y-y,1])
    for p in site.catalogue:
        if p['kind'] in ('road','lane','irrigation','crop','cable_tray'):continue
        box(p['center'],p['size'],p.get('yaw_deg',0),p.get('tilt_deg',0))
        for a in p.get('supports',[]):
            w=a.get('section_m',.075)
            box([*a['xy'],a['ground_z']+a['length']/2],[w,w,a['length']])
    print(site.preset,n,'static contact boxes')
def prepare(src,out,profile='maps-rc4'):
    shutil.copytree(src,out)
    path=out/'SolarLab-Maps.usda'
    path.write_text(path.read_text().replace(str(src.resolve()),str(out.resolve())))
    f=out/'europe';g=dict(np.load(f/'farm.npz'));j=json.loads((f/'farm.json').read_text())
    q=g['route']=repair(g['route'],g['lo'],g['free'])
    j['bounds']=[*g['lo'],*(g['lo']+(np.array(g['ground'].shape[::-1])-1)*CELL)]
    r=j['report'];r['route_m']=float(np.linalg.norm(np.diff(q,axis=0),axis=1).sum())
    r['built_module_m']=(g['frames'][:,7:9].astype(float).mean(0)-.02).round(5).tolist()
    j['seed']=100;j['profile']=profile
    j['hash']=hashlib.sha256(json.dumps(j,sort_keys=True).encode()+q.tobytes()+g['frames'].tobytes()+g['ground'].tobytes()).hexdigest()
    (f/'farm.json').write_text(json.dumps(j));np.savez_compressed(f/'farm.npz',**g)
    print('repaired',r['route_m'],j['bounds'])
    for k in ('agri','sand'):
        s=Usd.Stage.Open(str(out/k/'map.usdc'))
        solids(s,Site(yaml.safe_load(Path('configs/maps.yaml').read_text())['maps'][k]['site']))
        s.GetRootLayer().Save()
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('out',type=Path)
    a.add_argument('--src',type=Path,default=Path('data/maps/rc3') if Path('data/maps/rc3').exists() else Path('data/maps/v6'))
    a.add_argument('--profile',default='maps-rc4')
    x=a.parse_args();prepare(x.src,x.out,x.profile)
