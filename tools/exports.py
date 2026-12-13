from tools.power import *
totals={};out=[];models=[];summary=[]
for group,seeds in splits.items():
    seen=set();count=0
    for seed in seeds:
        for case in ['ordinary','dry']:
            folder=D/str(seed)/case
            h=pd.read_parquet(folder/'hourly.parquet')
            a=pd.read_parquet(folder/'daily.parquet')
            h['day']=h.time.dt.normalize()
            h['eligible_poa']=h.poa_wm2.where(h.eligible)
            stats=h.groupby(['policy','row','day']).agg(predicted_kwh=('p_pred_w','sum'),poa_mean=('poa_wm2','mean'),cell_c=('t_cell_c','mean'),max_elev=('elevation','max'),clipping=('clipping','any'),curtailment=('curtailment','any'),shade_risk_hours=('shade_risk','sum'),eligible_hours=('eligible','sum'),clean_ac_wh=('p_ac_clean_w','sum')).reset_index()
            stats.predicted_kwh/=1000
            daily=a.merge(stats,on=['policy','row','day'],validate='one_to_one')
            daily['event']=(daily.scenario=='dry')&(daily.day.dt.dayofyear==46)&daily.row.isin([1,2,4])
            daily['qualifying_rain']=daily.rain_mm>cfg['soiling']['cleaning_threshold_mm']
            daily['reference_wash']=daily.row==0
            daily['inspection_increment_kwh']=0.
            daily['split']=group
            daily.to_parquet(folder/'daily_enriched.parquet',index=False)
            b=daily[(daily.row>0)&(daily.policy=='none')].copy()
            for j in range(7):b[f'x{j}']=b.groupby('row').ratio.shift(6-j)
            b=b.dropna(subset=[f'x{j}' for j in range(7)])
            b.to_parquet(folder/'windows.parquet',index=False)
            summary.append(dict(split=group,seed=seed,case=case,windows=len(b),hourly=len(h),daily=len(a),layout=h.layout_hash.iloc[0],texture=json.loads((folder/'done.json').read_text())['texture']))
            out.append(daily)
            seen.add(h.layout_hash.iloc[0]);count+=len(h)
    totals[group]=dict(layouts=len(seen),hours=count)
a=pd.concat(out)
a.groupby(['split','seed','scenario','policy'])[['gross_kwh','net_kwh','charge_kwh','night_action']].sum().to_csv(R/'policy.csv')
pd.DataFrame(summary).to_csv(R/'counts.csv',index=False)
a['sr_bin']=np.floor(a.sr_true*100)/100
a.groupby(['split','scenario','policy','sr_bin','row']).size().to_csv(R/'diversity.csv')
save(R/'counts.json',totals)
print(totals)
