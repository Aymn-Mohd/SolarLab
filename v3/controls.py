"""Recreate the frozen 40/100-row default policies and export joinable telemetry."""
from solar.study import *
dest=Path('data/v3/SolarLab-0.3/control')
def materialize(key):
    seed,n=key;root=dest/f'{seed}-{n}'
    if (root/'complete.json').exists():return
    root.mkdir(parents=True,exist_ok=True)
    c=scenario(seed,'event',n);c['service']['threshold']=json.loads((ROOT/'v3/tuning.json').read_text())['threshold']
    w=World(c);d=w.d
    results={v['policy']:v for v in json.loads(Path(f'data/v3/study/{seed}.json').read_text()) if v['rows']==n and v['variant']=='default'}
    write(root/'layout.json',w.panels);write(root/'config.json',c)
    def save(a,name):a.to_parquet(root/(name+'.parquet'),index=False,compression='zstd')
    save(pd.DataFrame(dict(time=w.time,day=np.repeat(np.arange(d),24),poa_wm2=w.g.ravel(),air_c=w.air.ravel(),t_cell_c=w.temp.ravel(),elevation=w.elev.ravel(),azimuth=w.az.ravel(),rain_mm=w.rain.repeat(24),tariff=w.price.repeat(24),eligible=w.good.ravel())),'weather')
    save(pd.DataFrame(dict(time=w.time,clean_dc_w=w.clean.ravel(),clean_ac_w=w.clean_ac.ravel())),'clean_truth')
    base=None;ledger=[];actions=[];states=[];obs=[]
    day=np.repeat(np.arange(d),n);row=np.tile(np.arange(n),d)
    for policy in POLICIES:
        v=run(w,policy,True,base)
        if base is None:base=v['daily']
        assert results[policy]['layout']==w.layout
        for k in ['net_kwh','meter_kwh','gross_kwh','cleans','inspections']:
            assert abs(v[k]-results[policy][k])<1e-9
        actions+=v['actions']
        ledger.append(pd.DataFrame(dict(day=np.arange(d),policy=policy,ac_kwh=v['daily'],gross_kwh=v['gross'],charge_kwh=v['spend'],net_kwh=v['gross']-v['spend'],elapsed_h=v['hours'])))
        common=dict(policy=policy,day=day,row=row)
        states.append(pd.DataFrame(dict(**common,sr_true=v['sr'].ravel(),dirty_dc_kwh=v['dc'].sum(1).ravel()/1000,ac_kwh=v['ac'].sum(1).ravel()/1000)))
        obs.append(pd.DataFrame(dict(**common,observed_ratio=v['obs'].ravel(),inspection_sr=v['inspection'].ravel(),estimated_sr=v['estimate'].ravel(),half_width=v['half_width'].ravel(),clean_tonight=v['clean'].ravel())))
        if policy=='threshold':
            measured=v['dc']*w.factor;measured[np.broadcast_to(w.missing[:,None,:],measured.shape)]=np.nan
            save(pd.DataFrame(dict(time=w.time.repeat(n),row=np.tile(np.arange(n),24*d),meter_w=measured.ravel(),clipped=v['clip'].ravel(),curtailed=v['cur'].ravel())),'threshold_meter')
            save(pd.DataFrame(dict(time=w.time.repeat(n),row=np.tile(np.arange(n),24*d),dirty_dc_w=v['dc'].ravel(),export_w=v['ac'].ravel())),'threshold_truth')
    save(pd.DataFrame(actions),'actions');save(pd.concat(ledger),'ledger')
    save(pd.concat(states),'row_truth')
    allobs=pd.concat(obs);save(allobs[allobs.policy!='oracle'],'decisions')
    write(root/'complete.json',dict(seed=seed,rows=n,layout=w.layout,days=d,actions=len(actions),policies=len(POLICIES)))
    print('verified',seed,n,len(actions),flush=True)
if __name__=='__main__':
    with ProcessPoolExecutor(4) as p:list(p.map(materialize,product(range(5000,5050),[40,100])))
