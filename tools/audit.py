"""Independent physics and label audit. No change to calibrated models."""
from tools.power import *
from PIL import Image
def audit():
    report={}
    for group,seeds in splits.items():
        tables=[]
        for seed in seeds:
            ordinary=D/str(seed)/'ordinary'
            layouts=json.loads((ordinary/'source/layout.json').read_text())
            truth=json.loads((ordinary/'done.json').read_text())
            assert hashlib.sha256(json.dumps(layouts,sort_keys=True).encode()).hexdigest()==truth['layout']
            for case in ['ordinary','dry']:
                folder=D/str(seed)/case
                a=pd.read_parquet(folder/'daily.parquet');h=pd.read_parquet(folder/'hourly.parquet')
                assert not h.duplicated(['seed','layout_hash','scenario','policy','time','row']).any()
                assert not a.duplicated(['seed','layout_hash','scenario','policy','day','row']).any()
                assert (h[h.row==0].sr_true==1).all()
                assert np.allclose(h.p_meas_w,h.p_dc_soiled_w*h.meter_factor,atol=1e-9,rtol=0)
                assert (a.groupby(['day','policy']).night_action.sum()<=cfg['policy']['rows_per_night']).all()
                assert (a[a.row==0].night_action==False).all()
                assert h.loc[h.eligible,'clipping'].sum()==0
                assert h.loc[h.eligible,'shade_risk'].sum()==0
                assert (h.loc[h.eligible,'poa_wm2']>=400).all()
                E=h.groupby('policy').p_ac_soiled_w.sum()/1000
                for k,v in a.groupby('policy'):
                    assert abs((E[k]-E['none'])-v.gross_kwh.sum())<1e-9
                    assert abs(v.net_kwh.sum()+v.night_action.sum()*50/900-v.gross_kwh.sum())<1e-9
                tables.append([len(h),len(a),int(h.eligible.sum()),int(a.night_action.sum())])
        report[group]=dict(zip(['hours','days','eligible','actions'],map(int,np.sum(tables,axis=0))))
    labels=[json.loads(l) for l in (D/'100/dry/none-45-12/labels.jsonl').read_text().splitlines()]
    errors=[]
    for l in labels:
        for p in l['panels']:
            if p['usable']:assert p['angle']<80 and p['area']>=1500 and p['row']==l['corridor']+1
        errors.append(abs(l['wh']-85*l['seconds']/3600))
    assert max(errors)<1e-9
    report['max_wh_error']=max(errors)
    save(R/'audit.json',report)
    print(report)
if __name__=='__main__':
    import hashlib
    audit()
