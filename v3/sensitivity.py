"""Post-freeze descriptive perturbation between nominal and no-service limits."""
from solar.study import *
def probe(seed):
    out=[]
    for n in [40,100]:
        c=scenario(seed,'event',n)
        c['service'].update(threshold=.01,clean_wh=70,clean_s=360,max_s=2700)
        c['rover'].update(battery_wh=240,speed_mps=.3)
        w=World(c);none=run(w,'none')['daily']
        for p in POLICIES:
            v=run(w,p,base=none);v.pop('daily')
            assert v['max_wh']<=216.00001 and v['max_night_h']<=.750001
            out.append(dict(seed=seed,rows=n,**v))
    return out
if __name__=='__main__':
    with ProcessPoolExecutor(4) as pool:t=pd.DataFrame([v for a in pool.map(probe,range(5000,5050)) for v in a])
    t.to_parquet('data/v3/sensitivity.parquet',index=False)
    print(t.groupby(['rows','policy'])[['cleans','net_kwh']].mean())
