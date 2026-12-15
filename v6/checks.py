from pathlib import Path
import json,numpy as np,cv2
from scipy.spatial import cKDTree
p=Path('data/v5/bench/e1b/gazebo/raw-0/100-018')
a=[np.fromfile(f,dtype='<f4').reshape(-1,4)[:,:3] for f in sorted((p/'velodyne').glob('*.bin'))]
def summary(a):
 x=np.vstack(a);dist=np.linalg.norm(x,axis=1)
 def at(dx):
  e=np.concatenate([cKDTree(v).query(u+[dx,0,0])[0] for u,v in zip(a[1:],a)])
  return [float(np.mean(e<.1)),float(np.median(e))]
 return dict(points=len(x),min_range=float(dist.min()),max_range=float(dist.max()),no_motion=at(0),true_translation=at(.25))
info=dict(scans=len(a),unique=len(set(i.tobytes() for i in a)),periods=np.unique(np.diff(np.loadtxt(p/'groundtruth.txt')[:,0])).tolist(),ground_share=float(np.mean(np.vstack(a)[:,2]<-.55)),raw=summary(a),posts=summary([x[(x[:,2]>-.55)&(x[:,2]<-.14)] for x in a]))
print(info)
Path('data/v6/overlap.json').write_text(json.dumps(info))
root=Path('data/v6/paired')
rgb=lambda f:cv2.imread(str(f)).astype(float)
before=rgb(root/'dry/0000.png')
diff={}
for d in root.glob('*/render.json'):
 if d.parent.name=='live':continue
 a=rgb(d.parent/'0000.png')
 diff[d.parent.name]=float(abs(a-before).mean())
 assert json.loads((d.parent/'0000.json').read_text())['pose']==[6,3,0,0,600]
assert all(diff[k]>0 for k in ['clean','heavy','light','reverse','cloud','haze'])
for d in Path('data/v6/vpr').glob('10[01]-*-?'):
 poses=json.loads((d/'snapshot.json').read_text())['poses']
 assert len(poses)==280
 assert len(set(f.read_bytes() for f in d.glob('*.png')))==280
 assert all(json.loads((d/f'{i:04}.json').read_text())['pose']==pose for i,pose in enumerate(poses))
print(diff)
Path('data/v6/weather_mae.json').write_text(json.dumps(diff))
