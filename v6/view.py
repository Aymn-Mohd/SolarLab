import numpy as np,cv2,json,base64
from pathlib import Path
root=Path('data/v6');out=Path('releases/v0.6-dev')
def read(path):return json.loads(path.read_text())
def photo(path,w=480):
 a=cv2.imread(str(path))
 if a.shape[1]>w:a=cv2.resize(a,(w,round(a.shape[0]*w/a.shape[1])),interpolation=cv2.INTER_AREA)
 return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',a,[1,89])[1]).decode()
def curve(path):
 a=np.loadtxt(path)
 return (a[:,1:4]-a[0,1:4]).round(5).tolist()
d=read(out/'measurements.json')
d['rviz']=photo(root/'rviz.png',1400)
d['curves']=[curve(Path('data/v5/bench/e1b/gazebo/twin.examples-Kiss-100,101-n0/100-018/estimated.tum')),curve(root/'kiss/0-100-018.tum'),curve(root/'lio/100/estimated.tum')]
d['vprPhotos']=[photo(root/f'vpr/100-5-{k}/0018.png') for k in [0,1]]
d['irPhotos']=[[photo(root/f'ir/100-{k:03}-{t}.png',640) for t in [0,2,5,10,20,40]] for k in [2,18]]
d['dunes']=[photo(root/f'dunes-{k}.png',1000) for k in ['orbit','follow','rover']]
for k,r in d['weather'].items():
 if k!='uneven':r['image']=photo(root/f'paired/{k}/0000.png')
 a=cv2.imread(str(root/f'paired/{k}-thermal.png'),-1)
 heat=cv2.applyColorMap(np.uint8(np.clip((a.astype(float)/100-273.15-10)*4,0,255)),cv2.COLORMAP_INFERNO)
 r['heat']='data:image/png;base64,'+base64.b64encode(cv2.imencode('.png',heat)[1]).decode()
 r['sensor']=photo(root/f'paired/{k}-rgb.png')
d['track']=[]
for name,folder,tr,step in [('Original · native RGB-D',Path('data/v5/rtx/native/100-00'),root/'orb/native-100-00-rgbd-0.txt',1),('20 Hz · straight segment',root/'corridor',root/'corridor/rgbd-1.txt',5)]:
 if not tr.exists():continue
 raw=np.loadtxt(tr)
 if len(raw)<40:continue
 poses=read(folder/'snapshot.json')['poses']
 d['track'].append(dict(title=name,frac=float((raw[:,1]==2).mean()),n=len(raw),samples=[dict(i=i,image=photo(folder/f'{i:04}.png'),s=int(raw[i,1]),gt=poses[i][:2],xyz=raw[i,2:5].round(3).tolist(),t=poses[i][4]-25) for i in range(0,len(raw),step)]))
d['detail']={k:read(root/f'vpr/{k}.json') for k in ['thumb','boq','mix','netvlad']}
for a in d['detail'].values():
 for r in a:r.pop('matches')
html=Path('v6/view.html').read_text().replace('__PACK__',json.dumps(d,separators=(',',':'),allow_nan=False))
(out/'SolarLab-Results.html').write_text(html)
