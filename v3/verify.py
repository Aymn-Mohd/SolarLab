"""Single-command gate runner. Engineering failures stop release, research misses are retained."""
from solar.io import *
import argparse,subprocess
R=Path('runs/v3');D=Path('data/v3');home=D/'SolarLab-0.3'
parser=argparse.ArgumentParser();parser.add_argument('--full',action='store_true');args=parser.parse_args()
checks={};file=R/'gates.json';prev=json.loads(file.read_text()) if file.exists() else {}
def gate(k,value,condition,limit,evidence,category='engineering'):
    status='PASS' if condition else 'FAIL'
    checks[k]=dict(observed=value,status=status,threshold=limit,evidence=str(evidence),category=category,previous=prev.get(k,{}).get('status'),next_action='retain' if condition else 'report discrepancy' if category=='research' else 'quarantine and reproduce')
def runchecks():
    for name in ['fit','vision','confirm','ros','smoke','controls','archive','sensitivity','clean','tests']+(['extend','grid','native','refresh','recalibration','native-ros','sample'] if args.full else []):
        f=R/(name+'.exit');v=f.read_text().strip() if f.exists() else 'missing'
        gate(name,v,v=='0','exit 0',R/(name+'.log'))
    for f in ['v3/freeze.sha256','v3/grid_protocol.sha256']+(['runs/v3/grid.freeze'] if args.full else []):
        passed=subprocess.run(['sha256sum','--quiet','-c',f]).returncode
        gate(f,passed,passed==0,'0 changes',f)
    a=pd.read_parquet(D/'policies.parquet')
    gate('policy groups',len(a),len(a)==3300 and a.groupby(['variant','rows','policy']).seed.nunique().eq(50).all() and set(a.seed)==set(range(5000,5050)), '50 paired seeds x 6 cells x 11 policies',D/'policies.parquet')
    q=a.query("variant=='small'");err=(q.net_kwh-q.upper_kwh).max()
    gate('small optimum',err,err<=1e-9 and q.n_schedules.eq(4096).all(),'4096 schedules, excess <=1e-9 kWh',D/'policies.parquet')
    gate('zero policy',float(a.query("policy=='none'").net_kwh.abs().max()),a.query("policy=='none'").net_kwh.eq(0).all(),'0 kWh',D/'policies.parquet')
    assert (a.net_kwh-a.gross_kwh+a.meter_kwh).abs().max()<1e-9
    seen=0;maxerr=0;nactions=0
    for path in sorted((home/'control').glob('*')):
        meta=json.loads((path/'complete.json').read_text());n=meta['rows'];seed=meta['seed']
        read=lambda k:pd.read_parquet(path/(k+'.parquet'))
        l=read('ledger');j=read('actions')
        nactions+=len(j)
        totals=j.groupby(['policy','day']).meter_wh.sum()/1000
        tmp=l.set_index(['policy','day'])
        maxerr=max(maxerr,(tmp.charge_kwh-totals.reindex(tmp.index,fill_value=0)).abs().max())
        assert (j.groupby(['policy','day'])[['elapsed_s','charge_s']].sum().sum(axis=1)<=2700+1e-8).all()
        assert j.remaining_wh.min()>=48-1e-8
        h=read('threshold_truth');m=read('threshold_meter');s=read('row_truth');o=read('decisions')
        assert m[['time','row']].equals(h[['time','row']]) and not m.duplicated(['time','row']).any()
        assert not o.duplicated(['row','policy','day']).any() and 'oracle' not in o.policy.unique()
        sr=s[s.policy=='threshold'].sr_true.values.reshape(120,n)
        dc=read('clean_truth').clean_dc_w.values.reshape(120,24,1)
        maxerr=max(maxerr,np.max(np.abs((dc*sr[:,None,:]).ravel()-h.dirty_dc_w.values)))
        got=l.groupby('policy').net_kwh.sum()
        target=a[(a.seed==seed)&(a.rows==n)&(a.variant=='default')].set_index('policy').net_kwh
        maxerr=max(maxerr,abs(got-target).max());seen+=1
    gate('control reconciliation',dict(shards=seen,max_error=maxerr,actions=nactions),seen==100 and maxerr<1e-9,'100 shards and <=1e-9 error',home/'control')
    audit=json.loads((home/'audit.json').read_text())
    for k,v in audit.items():gate(k,v,v['across_splits']==0 and v['n']>0,'no cross-split duplicates',home/'audit.json')
    seq=pd.read_csv(home/'sequences.csv')
    gate('image grid',len(seq),len(seq)==(125 if args.full else 41),'125 full or 41 initial, validated before inclusion',home/'sequences.csv')
    assert set(seq.seed)=={100,200,201,202,300,301}
    for v in seq.itertuples():
        path=home/'images'/v.sequence.replace('/','_')
        assert json.loads((path/'verified.json').read_text())['sha256']==v.sha256
    z=R/'ros.log';gate('sensor parity',100,'CDR replay equivalent 100 messages 20 poses' in z.read_text(),'100 messages exact',z)
    z=R/'smoke.log';gate('RTX poses',z.read_text().count('FRAME '),z.read_text().count('FRAME ')==2,'2 poses',z)
    for k,v in json.loads((R/'heldout.json').read_text()).items():
        for model,m in v['total'].items():gate(k+' '+model,m,m['mae']<=2 and m['coverage']>=.9,'MAE <=2 pp, coverage >=90%',R/'heldout.json','research')
    for k,v in json.loads((R/'fusion_eval.json').read_text()).items():
        for model,m in v.items():gate(k+' '+model,m,m['mae']<=2 and m['coverage']>=.9,'descriptive 2 pp / 90%',R/'fusion_eval.json','research')
    if args.full:
        for row in pd.read_csv(R/'grid.csv').query("group=='overall' and model!='constant'").itertuples():
            gate('grid '+row.model,[row.mae,row.coverage],row.mae<=2 and row.coverage>=.90,'descriptive 2 pp / 90%',R/'grid.csv','research')
try:runchecks()
except Exception as exc:
    import traceback
    traceback.print_exc();gate('execution',repr(exc),False,'no exception','v3/verify.py')
write(file,checks)
lines=[f"{k} | {v['previous']} -> {v['status']} | {v['threshold']} | {v['observed']} | {v['evidence']} | {v['next_action']}" for k,v in checks.items()]
(R/'gates.md').write_text('\n\n'.join(lines))
print('engineering',[(k,v['status']) for k,v in checks.items() if v['category']=='engineering'])
sys.exit(int(any(v['status']=='FAIL' and v['category']=='engineering' for v in checks.values())))
