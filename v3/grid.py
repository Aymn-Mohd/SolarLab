from image_net import *
import hashlib
def write(path,obj):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2));tmp.replace(path)
def grid(seed):
    for d in [10,25,44,45,52,60,85,110]:
        for h in [9,12,15]:
            p=D/str(seed)/'dry'/f'none-{d}-{h}'
            assert (p/'.done').exists()
            sh=Path('data/v3/SolarLab-0.3/images')/f'{seed}_dry_none-{d}-{h}'
            assert (sh/'verified.json').exists()
            x=pd.read_parquet(p/'crops.parquet')
            assert x.seed.eq(seed).all() and x.row.min()>0
            yield d,h,x
def train():
    f=R/'grid.pt';a=pd.concat([v for s in [201,202] for d,h,v in grid(s)],ignore_index=True)
    X=t.from_numpy(np.stack([tensor(p) for p in a.file]));y=t.tensor(a.sr.to_numpy(),dtype=t.float32)
    optimizer=t.optim.Adam(model.parameters(),lr=.002);start=0
    if f.exists():
        v=t.load(f);model.load_state_dict(v['net']);optimizer.load_state_dict(v['opt']);t.set_rng_state(v['rng']);start=v['epoch']
    for epoch in range(start,10):
        for b in t.randperm(len(X)).split(64):
            loss=nn.functional.l1_loss(model(X[b]),y[b]);optimizer.zero_grad();loss.backward();optimizer.step()
        tmp=f.with_suffix('.new');t.save(dict(net=model.state_dict(),opt=optimizer.state_dict(),epoch=epoch+1,rng=t.get_rng_state(),mean=float(y.mean()),n=len(y)),tmp);tmp.replace(f)
        print(epoch+1,len(y),float(loss.detach()),flush=True)
    return t.load(f)
@t.no_grad()
def predict(seed):
    h=pd.read_parquet(D/str(seed)/'dry/hourly.parquet')
    h=h[(h.policy=='none')&h.eligible].copy()
    h['ratio']=h.p_meas_w/h.p_pred_w
    rows=[]
    for day,hour,a in grid(seed):
        a['image']=model(t.from_numpy(np.stack([tensor(p) for p in a.file]))).numpy()
        obs=h[(h.time.dt.dayofyear==day+1)&(h.time.dt.hour<=hour)]
        fallback=obs.empty
        if fallback:obs=h[h.time.dt.dayofyear==day]
        for r,v in a.groupby('row'):
            rows.append(dict(seed=seed,row=r,day=day,hour=hour,truth=float(v.sr.iloc[0]),power=float(obs[obs.row==r].ratio.mean()),image=float(v.image.mean()),fallback=fallback,crops=len(v)))
    return pd.DataFrame(rows)
def combine(g,w):
    g=g.copy();g['fusion']=g.power*w+g.image*(1-w);return g
ck=train();model.load_state_dict(ck['net']);model.eval()
cal=predict(200);params={}
for hour,g in cal.groupby('hour'):
    mse=[np.mean((g[k]-g.truth)**2) for k in ('image','power')]
    weight=float(mse[0]/sum(mse));g=combine(g,weight)
    params[str(hour)]=dict(power_weight=weight,half={k:float(np.quantile(abs(g[k]-g.truth),.95,method='higher')) for k in ['power','image','fusion']})
write(R/'grid-cal.json',params)
(R/'grid.freeze').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in [R/'grid.pt',R/'grid-cal.json',Path('v3/grid.py'),Path('v3/EXTENSION.md')]))
results=[];scores=[]
for seed in [300,301]:
    for hour,g in predict(seed).groupby('hour'):
        p=params[str(hour)];g=combine(g,p['power_weight']);g['constant']=ck['mean']
        for k in ['image','power','fusion']:g[k+'_band']=p['half'][k]
        results.append(g)
a=pd.concat(results);a.to_parquet('data/v3/grid.parquet',index=False)
for name,v in [('overall',a),*a.groupby('hour'),*a.groupby('seed')]:
    for k in ['power','image','fusion','constant']:
        err=v[k]-v.truth
        scores.append(dict(group=str(name),model=k,n=len(v),mae=100*abs(err).mean(),rmse=100*np.sqrt((err**2).mean()),bias=100*err.mean(),coverage=None if k=='constant' else (abs(err)<=v[k+'_band']).mean(),width_pp=None if k=='constant' else 200*v[k+'_band'].mean()))
report=pd.DataFrame(scores);report.to_csv(R/'grid.csv',index=False);print(report.to_string(index=False))
