import torch as t,numpy as np,pandas as pd,json,sys
from pathlib import Path
from torch import nn
t.manual_seed(498);t.set_num_threads(2)
R=Path('runs/v1'); D=Path('data/v1')
splits=json.loads((R/'splits.json').read_text())
def samples(group,case):
    z=[]
    for seed in splits[group]:
        a=pd.read_parquet(D/str(seed)/case/'daily.parquet')
        a=a[(a.policy=='none')&(a.row>0)].sort_values(['row','day']).copy()
        for j in range(7):a[f'x{j}']=a.groupby('row').ratio.shift(6-j)
        z.append(a.dropna())
    return pd.concat(z,ignore_index=True)
def X(a):return t.tensor(a[[f'x{i}' for i in range(7)]].values,dtype=t.float32)[:,:,None]
class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.gru=nn.GRU(1,16,batch_first=True)
        self.out=nn.Linear(16,1)
    def forward(self,x):return self.out(self.gru(x)[0][:,-1]).flatten()
model=Net()
file=R/'gru.pt'
if 'fit' in sys.argv:
    a=samples('train','ordinary');x=X(a);mu=x.mean();sd=x.std()
    x=(x-mu)/sd;y=(t.Tensor(a.sr_true.values)-mu)/sd
    opt=t.optim.Adam(model.parameters(),lr=.006)
    start=0
    if file.exists():
        ck=t.load(file);model.load_state_dict(ck['model']);opt.load_state_dict(ck['opt']);start=ck['epoch'];t.set_rng_state(ck['rng'])
    for epoch in range(start,24):
        for b in t.randperm(len(x)).split(256):
            opt.zero_grad();loss=nn.functional.smooth_l1_loss(model(x[b]),y[b],beta=.1);loss.backward();opt.step()
        t.save(dict(model=model.state_dict(),opt=opt.state_dict(),epoch=epoch+1,mu=mu,sd=sd,rng=t.get_rng_state()),R/'gru.tmp')
        (R/'gru.tmp').replace(file)
        print(epoch+1,float(loss.detach()),flush=True)
ck=t.load(file);model.load_state_dict(ck['model']);model.eval()
@t.no_grad()
def predict(a):return (model((X(a)-ck['mu'])/ck['sd'])*ck['sd']+ck['mu']).numpy()
def residuals(a):
    a['gru']=predict(a)
    return (a[['gru','ratio','legacy600']].sub(a.sr_true,axis=0))*100
cal=residuals(samples('cal','ordinary'))
width=cal.abs().quantile(.95,interpolation='higher')
def report(err):
    return {k:dict(n=len(v),mae=v.abs().mean(),rmse=np.sqrt((v*v).mean()),bias=v.mean(),coverage=(v.abs()<=width[k]).mean(),width_pp=2*width[k]) for k,v in err.items()}
for group in ['validation'] if 'validation' in sys.argv else ['dev']:
    results={}
    for case in ('ordinary','dry'):
        a=samples(group,case);err=residuals(a)
        results[case]=dict(total=report(err),seeds={str(j):report(x) for j,x in err.groupby(a.seed)})
        print(case,results[case]['total'])
        a.to_parquet(D/f'{group}-{case}-predictions.parquet',index=False)
    (R/(group+'.json')).write_text(json.dumps(results,indent=2))
