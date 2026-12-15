"""Matched synthetic observations at a frozen Maps electrical snapshot."""
from pathlib import Path
import json,csv,sys,yaml
import numpy as np
from scipy.spatial import cKDTree
from v88.site import Site
from maps.farm import Farm
from v8.poses import Rig,tum,T0,Rot,rot
from v8.sensors import Sensors

def map_scans(history,scans):
    # Local odometry prediction from encoder increments and gyro only. No pose input.
    pos=np.zeros(3);R=np.eye(3);cloud=[];tracks=[];minimum=1.
    for i,(frame,q) in enumerate(zip(history,scans)):
        if i:
            pos+=R[:,0]*.13*(frame['wheel_rad']-history[i-1]['wheel_rad'])
            R=R@Rot.from_rotvec(np.array(frame['gyro'])*.5).as_matrix()
            prior=pos.copy();prior_R=R.copy()
            tree=cKDTree(np.vstack(cloud[-4:]))
            # Point-to-plane ICP. Plane normals avoid locking onto a repeated beam pattern
            # on flat ground. Gaussian encoder and gyro priors constrain unobservable axes.
            _,neighbors=tree.query(tree.data,k=8)
            z=tree.data[neighbors];z=z-z.mean(1,keepdims=True)
            eig,vec=np.linalg.eigh(z.transpose(0,2,1)@z)
            normals=vec[:,:,0];flat=(eig[:,0]<.1*eig[:,1])&(eig[:,1]>1e-6)
            for _ in range(4):
                rel=q@R.T;u=rel+pos
                dist,idx=tree.query(u,distance_upper_bound=.15);ok=dist<.15
                minimum=min(minimum,ok.mean())
                ok[ok]=flat[idx[ok]]
                if ok.sum()<15:
                    frame['icp_rejected']=True;pos,R=prior,prior_R;break
                n=normals[idx[ok]]
                e=np.sum(n*(tree.data[idx[ok]]-u[ok]),axis=1)
                J=np.column_stack([n,np.cross(rel[ok],n)])
                weights=np.minimum(1,.015/np.maximum(abs(e),1e-9))
                D=np.diag((.025/np.array([.003,.004,.006,.002,.002,.002]))**2)
                offset=np.r_[prior-pos,Rot.from_matrix(prior_R@R.T).as_rotvec()]
                M=J.T*weights
                dx=np.linalg.solve(M@J+D,M@e+D@offset)
                pos+=dx[:3];R=Rot.from_rotvec(dx[3:]).as_matrix()@R
            frame['correction_m']=float(np.linalg.norm(pos-prior))
        cloud.append((q@R.T+pos).astype('f'));tracks.append(pos.copy())
        frame['estimated_lidar_pose']=[*pos,*Rot.from_matrix(R).as_quat()]
    return np.asarray(tracks),float(minimum)

def run(key,l,src,out,case):
    out.mkdir()
    root=cfg['maps'][key]['site']
    site=Farm(Path(cfg['out'])/key) if key=='europe' else Site(root)
    assert site.hash==l['hash']
    site.catalogue=[p for p in l['catalogue'] if p['kind'] not in ('road','lane')]
    s=Sensors(site,100,camera_range=12 if key=='agri' else 6);rig=Rig(160,120)
    def read(scope):
        with (src/(key+'-mature')/(case+'-'+scope+'.csv')).open() as f:return list(csv.DictReader(f))
    rows=read('rows');panels=read('panels')
    plant=dict(sun=l['sky'][12],sr={int(k['row']):float(k['sr']) for k in rows},temp=25.,canopy_temp=27.,
        module_c={p['panel_id']:float(p['cell_c']) for p in panels},transmission={p['panel_id']:float(p['transmission']) for p in panels})
    assert set(plant['module_c'])<=s.ids.keys()
    history=[];scans=[];truth=[];hits=returns=visible=0
    tree=cKDTree([p['center'][:2] for p in site.catalogue])
    extent=max(max(p['size']) for p in site.catalogue)+s.camera_range+1
    for i in range(36):
        if Path('runs/usage-hold/PAUSED').exists():raise SystemExit(75)
        ns=T0+500000000*i;d=.55+.2*i;B=site.pose(d);yaw=np.arctan2(B[1,0],B[0,0])
        m=rig.measure(B,yaw);m['side'][:3,:3]=m['side'][:3,:3]@rot('x',np.deg2rad(-34))
        if key=='agri':
            # Elevated canopy requires a steeper inspection pitch. Keep RGB and IR co-located.
            for name in ('inspection','thermal'):m[name][:3,:3]=m[name][:3,:3]@rot('x',np.deg2rad(35))
        nearby=[site.catalogue[k] for k in tree.query_ball_point(B[:2,3],extent)]
        views,points,scan,labels=s.read(m,nearby,ns,plant)
        arrays={cam+'_'+k:v for cam,img in views.items() for k,v in img.items()}
        ids=set()
        for v in views.values():
            mask=v['semantic']==s.classes.get('crop',-1);hits+=int(mask.sum())
            assert (v['depth'][mask]>0).all() and (v['instance'][mask]>0).all()
            ids.update(s.items[j]['id'] for j in np.unique(v['instance']) if j and s.items[j]['kind']=='panel')
        visible+=len(ids)
        lid=s.lidar_instances;returns+=int((s.kind[lid]==s.classes.get('crop',-1)).sum())
        rng=np.random.default_rng([100,i,77]);before=site.pose(d-.01);after=site.pose(d+.01)
        R=B[:3,:3];acc=R.T@((after[:3,3]+before[:3,3]-2*B[:3,3])/.025**2+[0,0,9.81])
        rate=Rot.from_matrix(before[:3,:3].T@after[:3,:3]).as_rotvec()/.05
        imu=np.r_[acc,rate]+rng.normal(0,.002,6)
        noisy=dict(imu=imu,gnss_enu=B[:3,3]+.65*R[:,2]+rng.normal(0,.1,3),wheel_rad=np.full(4,(d*1.005+rng.normal(0,.001))/.13),row_dc=np.array([float(k['dc_w']) for k in rows])*(1+rng.normal(0,.003,len(rows))))
        np.savez_compressed(out/f'{i:03}.npz',**arrays,**noisy,lidar=points,scan=scan,lidar_instance=lid,lidar_semantic=s.kind[lid])
        scans.append(points[:,:3]);truth.append(B[:3,3]+.65*R[:,2])
        history.append(dict(ns=ns,poses={k:tum(v) for k,v in m.items()},distance_m=d,wh=i*.5*85/3600,gyro=imu[3:].tolist(),wheel_rad=float(noisy["wheel_rad"][0]),visible_panels=sorted(ids)))
    tracks,overlap=map_scans(history,scans)
    origin=site.pose(.55)
    rmse=np.sqrt(np.mean(np.sum((tracks-(np.array(truth)-truth[0])@origin[:3,:3])**2,axis=1)))
    report=dict(map=key,case=case,layout=site.hash,frames=len(history),rejected=sum(h.get("icp_rejected",False) for h in history),min_icp_overlap=overlap,local_rmse_m=rmse,panel_views=visible,crop_pixels=hits,crop_returns=returns)
    print(report,flush=True)
    assert visible and (key!='agri' or hits and returns)
    (out/'summary.json').write_text(json.dumps(dict(**report,classes=s.classes,ids=s.ids,history=history,rows=[p['row'] for p in rows])))
if __name__=='__main__':
    cfg=yaml.safe_load(open('configs/maps.yaml'))
    data=json.load(open(sys.argv[1]));out=Path(sys.argv[3]);out.mkdir()
    for l in data['parks'].values():
        if l['stage']=='mature':
            key=data['maps'][l['preset']]['name'];run(key,l,Path(sys.argv[2]),out/key,'dust')
