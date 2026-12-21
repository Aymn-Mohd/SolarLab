"""Paired dry-season control experiment. Only observation arrays enter the estimator."""
import os, json, sys, hashlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
import pvlib
from solar.control import Budget, plan, scenario, farm
from solarfusion.model import GainTracker, predict, fuse
from solarfusion.drift import load
from solarfusion.patrols import SCHEDULES

DATA = Path(os.environ['LAB_DATA'])
MM = Path(os.environ['MM_ROOT'])
LAYOUTS = (300,301,302,303)
CASES = ('nominal','gain','late','missing')
ARMS = {'none':[], 'fixed':[], 'power':[], **SCHEDULES,
        **{'proxy_'+k:v for k,v in SCHEDULES.items()}}
D,N = 120,6
THRESHOLD = json.loads(Path('v3/tuning.json').read_text())['threshold']


def world(seed):
    if seed not in LAYOUTS:
        raise ValueError('validation only')
    root = DATA/str(seed)/'dry'
    route = json.loads((root/'mission.json').read_text())
    c = scenario(seed,'event',N)
    c['service']['threshold'] = THRESHOLD
    c['dust']['residual'] = 0.0  # v1 wash
    w = SimpleNamespace(cfg=c,base=farm(c),route=route,n=N,d=D,seed=seed)
    a = pd.read_parquet(root/'daily_enriched.parquet').query("policy=='none'").sort_values(['day','row'])
    h = pd.read_parquet(root/'hourly.parquet').query("policy=='none'").sort_values(['time','row'])
    assert set(a.seed)==set(h.seed)=={seed} and not a.duplicated(['day','row']).any()
    assert not h.duplicated(['time','row']).any() and len(h)==D*24*N
    w.days = a.day.drop_duplicates().dt.date.tolist()
    w.sr = a.sr_true.to_numpy().reshape(D,N)
    w.reset = a.wash.to_numpy().reshape(D,N)[:,0]
    assert np.flatnonzero(w.reset).tolist()==[60] and w.sr.min()>.7
    w.inc = np.diff(1-w.sr,axis=0,prepend=np.zeros((1,N)))
    w.inc[w.reset] = 0
    assert w.inc.min()>=-1e-12
    w.dc = h.p_dc_clean_w.to_numpy().reshape(D,24,N)
    factor = h.meter_factor.to_numpy().reshape(D,24,N)
    eligible = h.eligible.to_numpy().reshape(D,24,N)
    w.noise = np.nanmean(np.where(eligible,factor/factor[:,:,:1],np.nan),axis=1)
    np.testing.assert_allclose(w.noise*w.sr,a.ratio.to_numpy().reshape(D,N),atol=1e-12)
    w.ctx = np.column_stack([a.poa_mean/1000,a.cell_c/50,a.max_elev/90,np.log1p(a.rain_mm)]).astype('f').reshape(D,N,4)
    w.baseline = a.ac_kwh.to_numpy().reshape(D,N).sum(1)
    np.testing.assert_allclose(export(w,w.sr),w.baseline,rtol=0,atol=1e-9)
    w.trip = sum(route[k+'_wh'] for k in ('drive','idle','payload'))
    assert route['feasible'] and w.trip <= Budget(w).max_wh
    np.testing.assert_allclose(w.trip,route['e_total_wh'])
    w.missing = np.random.default_rng([seed,498,31]).random((D,N))<.30
    return w


def export(w,sr):
    return pvlib.inverter.pvwatts(w.dc*sr[:,None,:],6840,.96).sum((1,2))/1000


def observe(tracker,e,var,v,cal,valid):
    tracker.predict()
    if v is not None and valid:
        tracker.update(e,var*cal['s_e']**2,v[0],v[1]*cal['s_v']**2+cal['tau_v']**2)
    e,var = tracker.correct(e,var)
    return e if v is None else fuse(e,var,*v)[0]


def camera(v,changed,proxy,sr,original):
    if not changed:
        return v
    if not proxy:
        return None
    # Sensitivity only. Transport the matched camera error to the new state.
    return sr+(v[0]-original),v[1]


def simulate(ws,run_id,live=None,stop=None):
    run = MM/'runs'/f'val-yolo-s{run_id}'
    meta = json.loads((run/'metrics.json').read_text())['meta']
    assert meta['protocol']=='independent-cal-v3' and meta['seed']==run_id and meta['camera']=='yolo'
    net,_,cal,vision = load(run)
    groups = [(w,c,p) for w in ws for c in CASES for p in ARMS if live is None or not p.startswith("proxy_")]
    count = len(groups)
    shape = (count,D,N)
    sr,est = np.ones(shape),np.full(shape,np.nan)
    washed,changed = np.zeros(shape,bool),np.zeros((count,N),bool)
    history = np.full((count,N,7),np.nan)
    trackers = [[GainTracker() for _ in range(N)] for _ in groups]
    charge,patrol,used,flags = np.zeros((4,count,D))
    for day in range(D):
        for i,(w,c,p) in enumerate(groups):
            if w.reset[day]:
                changed[i] = False
            elif day:
                changed[i] |= washed[i,day-1]
                loss = np.where(washed[i,day-1],0,1-sr[i,day-1])
                sr[i,day] = 1-np.minimum(.30,loss+w.inc[day])
            gain = 1.02 if c=='gain' or (c=='late' and day>=26) else 1.
            z = sr[i,day]*w.noise[day]*gain
            if c=='missing':
                z[w.missing[day]] = np.nan
            history[i,:,:-1] = history[i,:,1:].copy()
            history[i,:,-1] = z
        if day<6:
            continue
        if day==stop:
            for i,(w,c,p) in enumerate(groups):
                if day in ARMS[p]:
                    live(w.seed,day,c,p,run_id,sr[i,day],0)
            return
        x = history[:,1:].reshape(-1,7)
        seq = np.stack([np.nan_to_num((x-1)*10),np.isfinite(x)],-1).astype('f')
        ctx = np.vstack([w.ctx[day,1:] for w,_,_ in groups])
        mu,var = predict(net,[seq,ctx])
        power = 1+mu.reshape(count,N-1)/100
        variance = var.reshape(count,N-1)/1e4
        for i,(w,c,p) in enumerate(groups):
            visit = day in ARMS[p]
            if visit:
                # Each pooled prediction uses 09, 12 and 15 h traversals.
                patrol[i,day] = (3 if live is None else 1)*w.trip/w.cfg['service']['eta']/1000
            est[i,day,0] = 1
            for j in range(1,N):
                v = None
                if visit:
                    if live is None:
                        raw = vision[w.seed,j,w.days[day]]
                        v = camera(raw,changed[i,j],p.startswith('proxy_'),sr[i,day,j],w.sr[day,j])
                    else:
                        v = live(w.seed,day,c,p,run_id,sr[i,day],j)
                    used[i,day] += int(v is not None)
                t = trackers[i][j]
                est[i,day,j] = observe(t,power[i,j-1],variance[i,j-1],v,cal,np.isfinite(history[i,j,-1]))
                flags[i,day] += t.flagged
            budget = Budget(w)
            policy = p if p in ('none','fixed') else 'threshold'
            if policy=='fixed':
                # One row per night, starting day 25, then every 30 days.
                row = (day-25)%30+1
                ids = [row] if day<D-1 and row<N and budget.add(row,'clean') else []
            else:
                ids = plan(w,day,policy,est[i,day],None,None,budget)
            washed[i,day,ids] = True
            charge[i,day] = sum(job['meter_wh'] for job in budget.jobs)/1000
            assert abs(charge[i,day]-budget.wh/budget.s['eta']/1000)<1e-12
    records = []
    for i,(w,c,p) in enumerate(groups):
        gross = export(w,sr[i])-w.baseline
        net = gross-charge[i]-patrol[i]
        if p=='none':
            np.testing.assert_allclose(sr[i],w.sr,atol=1e-12)
            np.testing.assert_allclose(net,0,atol=1e-9)
        assert not washed[i,-1].any() and not washed[i,:,0].any()
        records.append(pd.DataFrame(dict(model=run_id,layout=w.seed,case=c,arm=p,day=np.arange(D),
            gross=gross,clean_cost=charge[i],inspection=patrol[i],net=net,cleans=washed[i].sum(1),
            camera_rows=used[i],flags=flags[i],**{f'{k}_{j}':a[i,:,j] for j in range(1,N)
            for k,a in [('sr',sr),('estimate',est),('wash',washed)]})))
    return pd.concat(records,ignore_index=True)


if __name__=='__main__':
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    worlds = list(map(world,LAYOUTS))
    sources = [Path(__file__), Path('thesis/run.sh'),Path('v3/farm.yaml'),Path('v3/tuning.json'),
               *sorted(Path('solar').glob('*.py')),Path('sim.py'),*sorted((MM/'solarfusion').glob('*.py'))]
    sources += [DATA/str(k)/'dry'/f for k in LAYOUTS for f in ('mission.json','daily_enriched.parquet','hourly.parquet')]
    sources += [MM/'runs'/f'val-yolo-s{s}'/f for s in range(498,508)
                for f in ('metrics.json','predictions.parquet','weights.pt')]
    hashes = {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    manifest = out/'inputs.json'
    if manifest.exists() and json.loads(manifest.read_text())!=hashes:
        raise ValueError('inputs changed, choose a fresh output directory')
    if not manifest.exists() and list(out.glob('*.parquet')):
        raise ValueError('unverified shards')
    manifest.write_text(json.dumps(hashes,indent=2))
    for s in range(498,508):
        dest = out/f'{s}.parquet'
        if dest.exists():
            continue
        a = simulate(worlds,s)
        tmp = dest.with_suffix('.part')
        a.to_parquet(tmp,index=False)
        tmp.replace(dest)
        print(s,len(a),flush=True)
