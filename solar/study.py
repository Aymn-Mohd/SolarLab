from .control import *
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import time
def exact(w):
    """Enumerate every feasible one-clean-per-night schedule. No patrol helps a clairvoyant agent."""
    if w.n>5 or w.d>8 or w.cfg['service']['max_rows']!=1:raise ValueError('small benchmark required')
    cost=np.zeros(w.n);options=[0]
    for i in range(1,w.n):
        b=Budget(w)
        if b.add(i,'clean'):options.append(i);cost[i]=b.wh/1000/b.s['eta']
    paths=np.array(list(product(options,repeat=w.d-1)),dtype=np.int16)
    total=-cost[paths].sum(1);loss=np.zeros((len(paths),w.n))
    for k in range(w.d):
        if k:loss[np.arange(len(paths)),paths[:,k-1]]=w.cfg['dust']['residual']
        if w.reset[k]:loss[:]=0.
        loss=np.minimum(.3,loss+w.inc[k]);loss[:,0]=0
        # Identical states have identical export. Reuse the AC calculation across paths.
        states,rev=np.unique(loss,return_inverse=True)
        e=w.export(w.clean[k,:,None]*(1-states))[0].sum(0)/1000
        total+=e[rev.reshape(loss.shape)].sum(1)
    return float(total.max()-total[0]),paths[total.argmax()].tolist(),len(paths)
def cell(seed,n,variant):
    c=scenario(seed,'event',n)
    c['service']['threshold']=json.loads((ROOT/'v3/tuning.json').read_text())['threshold']
    if variant=='small':
        c['days']=7;c['dust'].update(rate=.009,event_day=2,event_loss=.1,grace=0)
        c['weather']['rain_days_per_year']=0;c['service']['max_rows']=1
    if variant=='tight':
        c['service'].update(clean_wh=90,clean_s=420,max_s=1800);c['rover'].update(battery_wh=240,speed_mps=.3)
    if variant=='residual':c['dust']['residual']=.035
    w=World(c)
    baseline=run(w,'none')['daily']
    upper=float(w.clean_ac.sum()*n/1000-baseline.sum());path=[];count=0
    if variant=='small':upper,path,count=exact(w)
    out=[]
    for policy in POLICIES:
        r=run(w,policy,base=baseline);r.pop('daily')
        assert r['max_night_h']<=c['service']['max_s']/3600+1e-9
        assert r['max_wh']<=c['rover']['battery_wh']*(1-c['service']['reserve'])+1e-9
        assert r['net_kwh']<=upper+1e-8,(seed,n,policy,r,upper)
        out.append(dict(seed=seed,rows=n,variant=variant,layout=w.layout,upper_kwh=upper,bound='exhaustive' if count else 'costless fully clean relaxation',opt_schedule=str(path),n_schedules=count,**r))
    return out
def trial(seed):
    dest=Path(f'data/v3/study/{seed}.json')
    if not dest.exists():
        a=[]
        for n,var in [(4,'small'),(40,'default'),(100,'default'),(40,'tight'),(100,'tight'),(40,'residual')]:a+=cell(seed,n,var)
        write(dest,a)
    return seed
def summarize(ids):
    a=pd.DataFrame([v for i in ids for v in json.loads(Path(f'data/v3/study/{i}.json').read_text())])
    a.to_parquet('data/v3/policies.parquet',index=False)
    a.groupby(['variant','rows','policy'])[['net_kwh','gross_kwh','meter_kwh','cleans','inspections','time_h']].mean().to_csv('runs/v3/policy_means.csv')
    pairs=[('gru','threshold'),('planner','threshold'),('risk','threshold'),('weekly','threshold'),('targeted','threshold'),('random','threshold'),('price','threshold'),('threshold','fixed')]
    rng=np.random.default_rng(4982026);rows=[]
    for (v,n),g in a.groupby(['variant','rows']):
        pivot=g.pivot(index='seed',columns='policy',values='net_kwh')
        upper=g.groupby('seed').upper_kwh.first()
        for i,j in pairs:
            diff=pivot[i]-pivot[j]
            for scale in ['kWh','capture' if v=='small' else 'relaxed_share']:
                y=diff if scale=='kWh' else (diff/upper)[upper>=.1]
                if not len(y):continue
                boot=rng.choice(y.values,(10000,len(y)),replace=True).mean(1)
                lo,hi=np.quantile(boot,[.00625,.99375]);low,high=np.quantile(boot,[.025,.975])
                rec=dict(variant=v,rows=n,a=i,b=j,scale=scale,n=len(y),mean=y.mean(),lo95=low,hi95=high,lo9875=lo,hi9875=hi)
                for margin in [.0025,.005,.01] if scale!='kWh' else [0]:
                    rec[str(margin)]='A better' if lo>margin else 'B better' if hi< -margin else 'equivalent' if lo>=-margin and hi<=margin else 'inconclusive'
                rows.append(rec)
    pd.DataFrame(rows).to_csv('runs/v3/paired.csv',index=False)
if __name__=='__main__':
    Path('data/v3/study').mkdir(exist_ok=True)
    if sys.argv[1]=='dev':
        start=time.time();trial(1500);print(time.time()-start)
    else:
        ids=range(5000,5050)
        with ProcessPoolExecutor(5) as pool:
            for i in pool.map(trial,ids):print('complete',i,flush=True)
        summarize(ids)
