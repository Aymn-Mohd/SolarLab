from pathlib import Path
import numpy as np,sys,json
from twin.examples import Kiss
from twin.metrics import trajectory

def score(extended):
    d=Path(sys.argv[1]);rows=[]
    gt=np.loadtxt(d/'reference.tum')
    for mode in ['raw','posts','fast']:
     if mode=='fast':
      est=np.loadtxt(d/'fast.tum',ndmin=2)
      ref=gt[1:]
     else:
      k=Kiss();k.reset();est=[]
      with (d/'clouds.bin').open('rb') as f:
       for i in range(300):
        if Path("runs/usage-hold/PAUSED").exists():raise SystemExit(75)
        n=int.from_bytes(f.read(4),'little')
        a=np.frombuffer(f.read(n*24),'<f4').reshape(-1,6)
        if mode=='posts':a=a[(a[:,2]>-.55)&(a[:,2]<-.14)]
        if len(a)<6:continue
        m=k.predict({'lidar':a[:,:4]})
        est.append([i/10,*m['xyz'],0,0,np.sin(m['yaw']/2),np.cos(m['yaw']/2)])
      np.savetxt(d/(mode+'.tum'),est)
      ref=gt[:-1]
     def dist(a):return float(np.linalg.norm(np.diff(np.array(a)[:,1:4],axis=0),axis=1).sum()) if len(a)>1 else 0
     metric=trajectory(ref,est)
     path=dist(est);true=dist(ref)
     frac=metric.get('matched',0)/300
     ok=frac>=.9 and .5<=path/true<=1.5 and (not extended or metric.get('status')=='ok')
     if extended and not ok:
      for key in ['ate_m','along_m','across_m','rpe_per_m']:metric[key]=None
     rows.append(dict(**json.loads((d/'source.json').read_text()),method=mode,path=path,gt=true,tracked=frac,valid=ok,**metric))
    tmp=d/'result.tmp';tmp.write_text(json.dumps(rows));tmp.rename(d/'result.json')
    print(d,[(x['method'],x['tracked'],round(x['path'],3)) for x in rows])
