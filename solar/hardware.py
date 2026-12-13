"""Import measured channels without assuming Voc times Isc is operating power."""
from .core import *
COLUMNS=['time','run','mode','v_battery','a_battery','distance_m','isc_ref_a','isc_dirty_a','t_ref_c','t_dirty_c','alpha_per_c','baseline_ratio','charger_wh']
def ingest(path,c,out):
    a=pd.read_csv(path)
    if list(a)!=COLUMNS or a.empty or a.time.isna().any() or not a.time.astype(str).str.contains(r'(?:Z|[+-]\d\d:\d\d)$').all():raise ValueError('schema or missing zone')
    a.time=pd.to_datetime(a.time,utc=True)
    if not np.isfinite(a[COLUMNS[3:]]).all().all() or a.run.isna().any():raise ValueError('invalid readings')
    if (a[['v_battery','isc_ref_a','baseline_ratio']]<=0).any().any() or (a[['a_battery','distance_m','isc_dirty_a','charger_wh']]<0).any().any():raise ValueError('physical range')
    if not set(a['mode'])<={'drive','standby','inspect','clean','end'}:raise ValueError('activity')
    ends=a['mode'].eq('end')
    if (a.loc[~ends,'charger_wh']!=0).any():
        raise ValueError('charger_wh must be zero until the end of a run')
    if a.loc[ends,'charger_wh'].gt(0).nunique()>1:
        raise ValueError('supply paired charger readings for all runs or leave all zero')
    for _,g in a.groupby('run'):
        for mode in ('inspect','clean'):
            active=g['mode'].eq(mode)
            if (active & ~active.shift(fill_value=False)).sum()>1:
                raise ValueError('one contiguous service of each kind per run')
        if len(g)<2 or not g.time.is_monotonic_increasing or g.time.duplicated().any() or g['mode'].iloc[-1]!='end' or 'end' in g['mode'].values[:-1] or not g.distance_m.is_monotonic_increasing:raise ValueError('invalid run order')
    g=a.groupby('run')
    a['dt']=(g.time.shift(-1)-a.time).dt.total_seconds().fillna(0)
    a['m']=g.distance_m.shift(-1).sub(a.distance_m).fillna(0)
    a['wh']=a.v_battery*a.a_battery*a.dt/3600
    if (a.loc[a['mode']!='drive','m']>0).any():raise ValueError('unexpected motion')
    fr=1+a.alpha_per_c*(a.t_ref_c-25);fd=1+a.alpha_per_c*(a.t_dirty_c-25)
    if min(fr.min(),fd.min())<=0:raise ValueError('temperature correction')
    a['sr_isc']=a.isc_dirty_a/fd/(a.isc_ref_a/fr)/a.baseline_ratio
    c=copy.deepcopy(c);r=c['rover'];s=c['service']
    totals=a.groupby('mode')[['dt','m','wh']].sum()
    if {'drive','standby'}<=set(totals.index):
        v=totals.loc['drive'];idle=totals.loc['standby']
        if min(v['dt'],v.m,idle['dt'])<=0:raise ValueError('invalid duty')
        r['speed_mps']=float(v.m/v['dt']);r['P_idle_w']=float(idle.wh*3600/idle['dt'])
        r['P_payload_w']=0.;r['P_drive_w']=float(v.wh*3600/v['dt']-r['P_idle_w'])
    meter=a.loc[a['mode']=='end','charger_wh'].sum()
    if meter>0:s['eta']=float(a.wh.sum()/meter)
    for mode in ['inspect','clean']:
        if mode in totals.index:
            count=a[a['mode']==mode].run.nunique()
            s[mode+'_s']=float(totals.loc[mode,'dt']/count)
            if mode=='clean':s['clean_wh']=float(totals.loc[mode,'wh']/count)
    validate(c)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    a.to_parquet(out/'corrected.parquet',index=False)
    (out/'calibrated.yaml').write_text(yaml.safe_dump(c))
    report=dict(sha256=digest(path),battery_wh=a.wh.sum(),meter_wh=meter,median_isc_sr=a.sr_isc.median(),runs=a.run.nunique())
    write(out/'summary.json',report);return report
