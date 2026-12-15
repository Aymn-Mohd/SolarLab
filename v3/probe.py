"""Descriptive sensitivity. Frozen fusion, no model selection."""
from solar.est import *
a=pd.read_parquet('data/v3/fusion.parquet')
a=a[a.seed.isin([300,301])].copy()
meta=json.loads(Path('runs/v3/fusion.json').read_text())
weights=1/np.square(meta['scales']);out={}
for case in ['noon','gain','drift','missing','event','washed']:
    x=a.copy()
    if case=='event':x=x[(x.day==45)&x.row.isin([1,2,4])]
    if case=='washed':x=x[x.day==60]
    if case=='gain':x.power*=1.02
    if case=='drift':x.power*=1+.035*x.day/119
    if case=='missing':
        x.loc[np.random.default_rng(762).random(len(x))<.3,'power']=np.nan
    x.fusion=((x.power*weights[0]+x.image*weights[1])/weights.sum()).fillna(x.image)
    out[case]={}
    for col in ['power','image','fusion']:
        ok=x[col].notna();width=np.full(len(x),meta['half'][col])
        if col=='fusion':width[x.power.isna()]=meta['half']['image']
        out[case][col]=metrics(x.truth.values[ok],x[col].values[ok],width[ok])
write('runs/v3/secondary.json',out)
