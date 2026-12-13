"""Evaluate the locked image regressor and a variance-weighted power/vision model."""
from pathlib import Path
import numpy as np,pandas as pd,sys,json,torch as t
from PIL import Image
from torch import nn
from image_net import Model,tensor
R=Path('runs/v3');D=Path('data/v1')
t.set_num_threads(3);net=Model();net.load_state_dict(t.load(R/'cnn.pt')['model']);net.eval()
def collect(seeds,hours):
    out=[]
    for seed in seeds:
        h=pd.read_parquet(D/str(seed)/'dry/hourly.parquet')
        h=h[(h.policy=='none')&h.eligible].copy()
        for day in [44,45,60]:
            for hour in hours:
                folder=D/str(seed)/'dry'/f'none-{day}-{hour}'
                assert (folder/'.done').exists()
                a=pd.read_parquet(folder/'crops.parquet')
                with t.no_grad():a['image']=net(t.from_numpy(np.stack([tensor(p) for p in a.file]))).numpy()
                for row,v in a.groupby('row'):
                    sub=h[(h.row==row)&(h.time.dt.dayofyear==day+1)&(h.time.dt.hour<=hour)]
                    # If no qualifying hour has occurred use yesterday's last valid daily ratio.
                    if not len(sub):sub=h[(h.row==row)&(h.time.dt.dayofyear==day)]
                    assert len(sub) and v.sr.nunique()==1
                    out.append(dict(seed=seed,row=row,day=day,hour=hour,image=v.image.mean(),power=(sub.p_meas_w/sub.p_pred_w).mean(),truth=v.sr.iloc[0],crops=len(v)))
    return pd.DataFrame(out)
def score(a,scales):
    w=1/np.square(scales)
    a['fusion']=(w[0]*a.power+w[1]*a.image)/w.sum()
    return {k:np.array(a[k]-a.truth) for k in ['power','image','fusion']}
if sys.argv[1]=='cal':
    a=collect([200],[12]);scales=[float(np.sqrt(np.mean((a[k]-a.truth)**2))) for k in ('power','image')]
    q={k:float(np.quantile(abs(v),.95,method='higher')) for k,v in score(a,scales).items()}
    (R/'fusion.json').write_text(json.dumps(dict(scales=scales,half=q,n=len(a)),indent=2));print(scales,q)
else:
    meta=json.loads((R/'fusion.json').read_text());results={};allrows=[]
    for name,a in [('validation',collect([300,301],[12])),('lighting',collect([200],[9,15]))]:
        for hour,p in a.groupby('hour'):
            p=p.copy();summary={}
            for key,e in score(p,meta['scales']).items():
                half=meta['half'][key]
                summary[key]=dict(n=len(e),mae=np.mean(abs(e))*100,rmse=np.sqrt(np.mean(e**2))*100,bias=np.mean(e)*100,coverage=np.mean(abs(e)<=half),width_pp=200*half)
            results[name+str(hour)]=summary;allrows.append(p);print(name,hour,summary)
    pd.concat(allrows).to_parquet('data/v3/fusion.parquet',index=False)
    (R/'fusion_eval.json').write_text(json.dumps(results,indent=2))
