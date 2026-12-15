"""Verify release evidence against the actual run files, never rewrite captures."""
import json,sys,csv
from pathlib import Path
import numpy as np
from PIL import Image
from maps.farm import Farm,OCC
def check_patrol(path):
    farm=Farm('data/maps/rc1/europe')
    a=np.load(path/'patrol.npy')
    i=np.floor((a[:,2:4]-farm.lo)/OCC).astype(int)
    mask=farm.free[i[:,1],i[:,0]]
    print('patrol',len(a),'samples',np.count_nonzero(~mask),'outside',a[-1,1],'m',a[:,7].max(),'peak error',a[:,6].min(),'upright')
    if not mask.all():print('outside at',a[~mask,1].min(),a[~mask,1].max())
    assert a[-1,1]>=farm.length-1.5 and a[:,6].min()>.9 and mask.all()
def check_capture(path,src):
    info=json.loads((path/'done.json').read_text());frames=json.loads((path/'frames.json').read_text())
    assert info['n']==len(frames)>1
    for name in ['rows','panels']:
        p=path/(name+'.csv')
        assert p.read_bytes()==(src/(path.name+'-mature')/('dust-'+name+'.csv')).read_bytes()
        assert next(csv.DictReader(p.open()))['layout_sha256']==info['layout']
    depth=[];rgb=[]
    for q in frames:
        for kind,store in [('rgb',rgb),('depth',depth)]:
            a=np.array(Image.open(path/'nav'/kind/(q['tag']+'.png')))
            assert a.shape[:2]==(240,320) and a.std()>1
            store.append(a)
    assert np.all(np.diff([q['ns'] for q in frames])==50000000)
    assert np.all(np.diff([q['d'] for q in frames])>0)
    assert all(np.any(x!=y) for arr in [rgb,depth] for x,y in zip(arr,arr[1:]))
    print(path.name,'RTX + electrical parity PASS',len(frames))
if __name__=='__main__':
    check_patrol(Path(sys.argv[1]))
    for arg in sys.argv[2:]:check_capture(Path(arg),Path('runs/maps/rc/sample1'))
