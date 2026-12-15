from pathlib import Path
import cv2,numpy as np,json
from .bench import rtx
root=Path('data/v5/rtx')
cv2.setNumThreads(1)
mse=[];stats={}
for p in sorted((root/'compact').glob('*-*/*.depth.npy')):
    pair=[]
    for name in ['compact','native']:
        path=root/name/p.parent.name/p.name.split('.')[0]
        images={};rtx(images,str(path))
        mask=images['instance']>0
        assert mask.any() and images['rgb'].std()>2,path
        a=stats.setdefault(name,[0,0,0])
        a[0]+=int(mask.sum());a[1]+=int(np.count_nonzero(images['depth'][mask]));a[2]+=1
        pair.append(images['rgb'])
    mse.append(np.mean((pair[0].astype(float)-cv2.resize(pair[1],(320,240),interpolation=cv2.INTER_AREA))**2))
for name,(area,valid,n) in stats.items():
    print(name,n,valid/area,sum(p.stat().st_size for p in (root/name).glob('*-*/*')),max(int(s.split(',')[1]) for s in (root/(name+'.csv')).read_text().splitlines()))
print('paired RGB PSNR dB',10*np.log10(255**2/np.mean(mse)))
