from pathlib import Path
import json,sys,copy,math,os
import numpy as np,pandas as pd,pvlib as pv,yaml
import sim
R=Path('runs/v1')
D=Path('data/v1')
config_path=R/'config.yaml'
if not config_path.exists():
    config_path=Path(__file__).resolve().parents[1]/'experiments/v1/config.yaml'
cfg=yaml.safe_load(config_path.read_text())
splits=dict(dev=list(range(100,105)),train=list(range(200,216)),cal=list(range(216,220)),validation=list(range(300,304)))
def save(p,x):
    t=p.with_suffix('.tmp')
    t.write_text(json.dumps(x,indent=2,default=str,allow_nan=False))
    t.replace(p)
def trajectory(c,m):
    r=c['rover']; a=cfg['camera']; L=m['span_m']
    out=[]; dist=0
    for j,(u,v) in enumerate(zip(m['route'],m['route'][1:])):
        delta=np.subtract(v,u); l=np.linalg.norm(delta)
        for s in np.arange(0,l,r['frame_spacing_m']):
            x,y=u+s*delta/l
            out.append([x,y,math.degrees(math.atan2(*delta[::-1])),j//2 if j%2==0 and 0<=x<=L else -1,(dist+s)/r['speed_mps']])
        dist+=l
    if out: out.append([*v,out[-1][2],-1,m['time_s']])
    for k in ['drive','idle','payload']:
        m[k+'_wh']=r['P_'+k+'_w']*m['time_s']/3600
    m.update(feasible=bool(m['fit'] and m['battery_frac_used']<=1),poses=out,camera=a,robot=r,mode='kinematic')
    return m
def choose(est,policy,k,p):
    if policy=='fixed': return [i for i in range(1,len(est)) if (k+1)%30==(i-1)//p['rows_per_night']]
    if policy=='none': return []
    return [int(i) for i in np.argsort(est) if i and 1-est[i]>=p['threshold']][:p['rows_per_night']]
def generate(seed,case,root=D):
    if type(seed) is not int or not any(seed in ids for ids in splits.values()):
        raise ValueError('sealed or unknown seed')
    if case not in ('dry','ordinary'):
        raise ValueError('unknown scenario')
    dest=root/str(seed)/case
    if (dest/'done.json').exists():return
    dest.mkdir(parents=True,exist_ok=True)
    c=copy.deepcopy({k:cfg[k] for k in sim.DEFAULT})
    if case=='dry':
        c['weather']['rain_days_per_year']=0
        c['soiling'].update(farm_dust_events=[cfg['dust']],manual_wash_dates=[cfg['wash']])
    f,p,s=c['farm'],c['policy'],c['soiling']
    n,d=f['rows'],c['sim']['days']
    card,_=sim.run(c,seed,dest/'source')
    m=trajectory(c,card['mission'])
    save(dest/'mission.json',m)
    h=pd.read_parquet(dest/'source/hourly.parquet')
    days=pd.DatetimeIndex(h.time.unique()[::24])
    times=pd.DatetimeIndex(h.time.unique())
    site=c['site']; loc=pv.location.Location(site['lat'],site['lon'],site['tz'],site['altitude_m'])
    pos=loc.get_solarposition(times)
    sky=loc.get_clearsky(times,solar_position=pos)
    rain=np.array(card['rain']); wet=rain>s['cleaning_threshold_mm']
    wash=days.isin(pd.DatetimeIndex(s['manual_wash_dates'],tz=site['tz']))
    grace=pd.Series(wet).rolling(s['grace_period_days'],min_periods=1).max().values.astype(bool)
    g,rng,_,meter,texture,_=sim.streams(seed)
    rates=s['base_rate_per_day']*np.exp(s['rate_log_sigma']*rng.normal(size=n))
    noise=1+c['measurement']['power_noise_rel']*meter.normal(size=(d,24,n))
    clean=h.p_dc_clean_w.values.reshape(d,24,n)
    cap=c['pv']['pdc0_w_per_module']*f['panels_per_row']
    ac=lambda x:pv.inverter.pvwatts(x,cap,c['pv']['eta_inv_nom'])
    ref=clean[:,:,0]*noise[:,:,0]
    angle=math.degrees(math.atan2(f['length_m']*math.sin(math.radians(f['tilt_deg'])),m['gap_m']))
    elev=pos.apparent_elevation.values.reshape(d,24)
    poa=h.poa_wm2.values.reshape(d,24,n)[:,:,0]
    ok=(poa>=400)&(elev>max(10,angle))&(clean[:,:,0]<cap)&(ref>0)
    hourly=[]; daily=[]; totals={}
    for policy in ('none','night','fixed'):
        state=np.zeros(n); act=np.zeros((d,n),bool); sr=np.empty((d,n)); obs=sr.copy(); legacy=sr.copy()
        for k in range(d):
            if k: state[act[k-1]]=0
            if wet[k] or wash[k]: state[:]=0
            elif k==0:state[:]=s['initial_soiling']
            elif not grace[k]:state+=rates
            for ev in s['farm_dust_events']:
                if k==ev['day'] and not (wet[k] or wash[k]):state[ev['rows']]+=ev['add_loss']
            state[0]=0
            sr[k]=1-np.minimum(state,s['max_soiling'])
            meas=clean[k]*sr[k]*noise[k]
            def ratio(mask):return (meas[mask]/ref[k,mask,None]).mean(0)
            obs[k]=ratio(ok[k]); legacy[k]=ratio((poa[k]>=600)&(ref[k]>0))
            if k<d-1:act[k,choose(obs[k],policy,k,p)]=True
        if policy=='none':np.testing.assert_allclose(sr,card['sr'],atol=1e-12,rtol=0)
        dirty=clean*sr[:,None,:]; export=ac(dirty)
        if policy=='none':base=export
        E=lambda x:x.sum(1).ravel()/1000
        bill=act.ravel()*p['cleaning_wh_per_row']/1000/p['charge_efficiency']
        gross=E(export-base)
        totals[policy]=dict(gross_kwh=gross.sum(),charge_kwh=bill.sum(),net_kwh=(gross-bill).sum(),actions=int(act.sum()))
        common=dict(seed=seed,scenario=case,policy=policy,layout_hash=card['layout_hash'])
        day=pd.DataFrame(dict(day=days.repeat(n),row=np.tile(np.arange(n),d),sr_true=sr.ravel(),ratio=obs.ravel(),legacy600=legacy.ravel(),rain_mm=rain.repeat(n),grace=grace.repeat(n),wash=wash.repeat(n),night_action=act.ravel(),applied=np.vstack([np.zeros(n,bool),act[:-1]]).ravel(),gross_kwh=gross,charge_kwh=bill,net_kwh=gross-bill,clean_dc_kwh=E(clean),dirty_dc_kwh=E(dirty),measured_kwh=E(dirty*noise),ac_kwh=E(export),lost_kwh=E(ac(clean)-export),**common))
        idx=np.arange(d*n).reshape(d,1,n).repeat(24,1).ravel()
        overlay={k:day[k].values[idx] for k in ('rain_mm','grace','wash','applied')}
        hour=h.assign(**common,**overlay,sr_true=sr.repeat(24,axis=0).ravel(),p_dc_soiled_w=dirty.ravel(),p_ac_soiled_w=export.ravel(),p_meas_w=(dirty*noise).ravel(),meter_factor=noise.ravel(),p_ac_clean_w=ac(clean).ravel(),lost_kwh=(ac(clean)-export).ravel()/1000,p_pred_w=ref.ravel().repeat(n),elevation=elev.ravel().repeat(n),azimuth=pos.azimuth.values.repeat(n),dni=sky.dni.values.repeat(n),dhi=sky.dhi.values.repeat(n),clipping=dirty.ravel()>=cap,curtailment=False,shade_risk=(elev<=angle).ravel().repeat(n),eligible=ok.ravel().repeat(n))
        hourly.append(hour); daily.append(day)
    for name,frames in [('hourly',hourly),('daily',daily)]:
        tmp=dest/(name+'.tmp');pd.concat(frames,ignore_index=True).to_parquet(tmp,index=False);tmp.replace(dest/(name+'.parquet'))
    save(dest/'done.json',dict(seed=seed,texture=int(texture.integers(2**31)),layout=card['layout_hash'],totals=totals))
    print(seed,case,totals['night'],flush=True)
if __name__=='__main__':
    save(R/'splits.json',splits)
    for group in sys.argv[1:]:
        for seed in splits[group]:
            for case in ['ordinary','dry']:generate(seed,case)
            save(R/'progress.json',dict(last_seed=seed,stage=group))
