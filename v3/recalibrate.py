from solar.study import *
cfg=yaml.safe_load(Path(sys.argv[1]).read_text());out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
card=out/'input.json'
if card.exists():assert json.loads(card.read_text())['hash']==digest(sys.argv[1])
else:write(card,dict(hash=digest(sys.argv[1]),config=cfg))
def one(seed):
    f=out/f'{seed}.json'
    if f.exists():return json.loads(f.read_text())
    rows=[]
    for n in [40,100]:
        c=copy.deepcopy(cfg);c['seed']=seed;c['farm']['rows']=n;c['service']['threshold']=.01
        w=World(c);b=run(w,'none')['daily']
        for p in POLICIES:
            a=run(w,p,base=b);a.pop('daily');rows.append(dict(seed=seed,rows=n,**a))
    write(f,rows);return rows
if __name__=='__main__':
    with ProcessPoolExecutor(4) as pool:a=pd.DataFrame([v for result in pool.map(one,range(5000,5050)) for v in result])
    a.to_parquet(out/'policies.parquet',index=False)
    prior=pd.read_csv('runs/v3/policy_means.csv').query("variant=='default'").set_index(['rows','policy']).net_kwh
    comp=pd.concat([prior.rename('before'),a.groupby(['rows','policy']).net_kwh.mean().rename('after')],axis=1)
    for k in ['before','after']:comp[k+'_rank']=comp.groupby(level=0)[k].rank(ascending=False)
    comp['changed']=comp.before_rank!=comp.after_rank
    comp.to_csv(out/'ranking.csv');print(comp)
