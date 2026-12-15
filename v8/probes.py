"""Short local tile-edge retrieval and independent thermal controls. No sealed inputs."""
from pathlib import Path
import numpy as np,json,cv2
from .farm import Farm,TileCache
from .poses import Rig,basepose,T0
from .sensors import Sensors
from twin.examples import Nearest
root=Path('data/v8')
def run(seed):
 f=Farm(dict(seed=seed,rows=5,columns=12,features=dict(markers=True,inverters=True,combiners=True)))
 model=Sensors(f,seed);cache=TileCache(f,tile_m=4,radius_m=7);rig=Rig(160,120)
 m=Nearest();m.load({});truth=[];counts=[0,0,0];edges=0
 p=json.load(open(root/f'stream-{seed}-5-flat/plant.json'))[0]
 for query in [False,True]:
  for row in range(4):
   for x in [3.9,4.1,7.9,8.1,11.9,12.1,13.5]:
    y=3+6*row+.25*query
    # This test is flat, so terrain outside the demo map is exactly zero.
    cache.update(x,y,.4,0);assert cache.check() and cache.visible(x,y)==cache.reference(x,y)
    poses=rig.measure(basepose(x,y,0),0)
    frame=model.read(poses,list(cache.objects.values()),T0+int(1e9*(x+row*30+query*200)),p)[0]['inspection']['rgb']
    pred=m.predict(dict(rgb=frame,database=not query))
    if not query:truth.append((row,x))
    else:
     r,u=truth[pred['index']];counts[2 if r!=row else 1 if abs(u-x)>1 else 0]+=1
     edges+=1
 return dict(seed=seed,n=edges,correct=counts[0],wrong_position=counts[1],wrong_row=counts[2],wrr=counts[2]/edges,recall=counts[0]/edges)
if __name__=='__main__':
 rows=[run(i) for i in (100,101)]
 print(rows);(root/'retrieval.json').write_text(json.dumps(rows))
