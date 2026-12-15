"""The order is the USD point-instancer order, column first, tier second."""
from collections import Counter
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.spatial import cKDTree

def modules(meta,g):
    result=[];rows=Counter();k=0
    for i,t in enumerate(meta['tables']):
        row=t['row']
        for col in range(t['cols']):
            f=g['frames'][k];k+=1
            a=Rotation.from_quat(f[3:7]);r=a.as_matrix()
            yaw,tilt,roll=a.as_euler('ZXY',degrees=True)
            for j in range(t['rows']):
                center=f[:3]+r[:,1]*(j+.5-t['rows']/2)*f[8]
                result.append(dict(kind='panel',id=f'r{row:03}_p{rows[row]:04}',row=row,table=i,column=col,tier=j,
                     center=center.tolist(),size=[float(f[7])-.02,float(f[8])-.02,.035],yaw_deg=yaw,tilt_deg=tilt,
                     rotation=r.tolist(),string=f't{i:03}_s{j}'))
                rows[row]+=1
    assert len(rows)==24 and len(result)==10824 and k==len(g['frames'])
    return result

def shade(l):
    # Four quadrature points per module, projected into the solar plane for candidate lookup.
    p=[o for o in l['catalogue'] if o['kind']=='panel']
    c=np.array([o['center'] for o in p]);wh=np.array([o['size'][:2] for o in p])
    R=np.array([o.get('rotation',Rotation.from_euler('ZX',[o['yaw_deg'],o['tilt_deg']],degrees=True).as_matrix()) for o in p])
    samples=c[:,None,:]+np.einsum('nai,nki->nka',R[:,:,:2],wh[:,None]*np.array([[-1,-1],[-1,1],[1,-1],[1,1]])*.25)
    for h in l['sky']:
        sun=np.array([h[x] for x in ('east','north','up')])
        if sun[2]<=0:continue
        axis=Rotation.align_vectors([[0,0,1]],[sun])[0].as_matrix()[:2].T
        a=cKDTree(samples.reshape(-1,3)@axis).sparse_distance_matrix(cKDTree(c@axis),np.linalg.norm(wh,axis=1).max()/2+.001,output_type='ndarray')
        take=a['i']//4!=a['j'];i=a['i'][take];j=a['j'][take]
        n=R[j,:,2];den=n@sun
        t=((c[j]-samples.reshape(-1,3)[i])*n).sum(1)/np.where(abs(den)>1e-9,den,1)
        xy=np.einsum('nai,na->ni',R[j,:,:2],samples.reshape(-1,3)[i]+t[:,None]*sun-c[j])
        hit=(t>.001)&(abs(den)>1e-9)&(abs(xy)<wh[j]/2).all(1)
        mask=np.zeros(len(p)*4,bool);mask[i[hit]]=True
        h['shade']=mask.reshape(-1,4).mean(1).tolist()
    print(l['preset'],len(p),'shading complete',flush=True)
