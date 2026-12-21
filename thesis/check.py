"""Independent checks of the daily ledgers and export of paired layout contrasts."""
from experiment import *
from solarfusion.model import GainTracker

root = Path(sys.argv[1])
fresh = '--fresh' in sys.argv
arms = {k:v for k,v in ARMS.items() if not fresh or not k.startswith('proxy_')}
a = pd.concat([pd.read_parquet(root/f'{s}.parquet') for s in range(498,508)],ignore_index=True)
keys = ['model','layout','case','arm']
assert not a.duplicated(keys+['day']).any()
assert len(a)==10*4*4*len(arms)*120 and set(a.layout)==set(LAYOUTS)
assert set(a.arm)==set(arms) and set(a.case)==set(CASES)
assert a.groupby(keys).day.nunique().eq(D).all()
assert np.isfinite(a.net).all() and (a.clean_cost>=0).all()
np.testing.assert_allclose(a.net,a.gross-a.clean_cost-a.inspection,atol=1e-10)
assert a.query("arm=='none'").net.abs().max()<1e-9
assert a.query("day==119 or day<6").cleans.sum()==0
assert (a.query("arm=='fixed'").groupby(keys).cleans.sum()==19).all()
assert camera((.8,.01),True,False,.99,.8) is None
tracker=GainTracker()
observe(tracker,1.02,1e-6,(.9,1e-6),dict(s_e=1,s_v=1,tau_v=0),False)
assert tracker.m==0
for layout in LAYOUTS:
    w=world(layout)
    g=a[a.layout==layout].sort_values(keys+['day'])
    charge=np.zeros(len(g))
    valid=np.zeros(len(g))
    for j in range(1,N):
        mask=g[f'wash_{j}'].to_numpy()
        budget=Budget(w)
        assert budget.add(j,'clean')
        charge+=mask*budget.jobs[0]['meter_wh']/1000
        states=g[f'sr_{j}'].to_numpy().reshape(-1,D)
        actions=mask.reshape(-1,D)
        np.testing.assert_allclose(states[:,60],1)
        loss=np.where(actions[:,:-1],0,1-states[:,:-1])+w.inc[1:,j]
        loss[:,59]=0
        np.testing.assert_allclose(states[:,1:],1-loss,atol=1e-12)
        valid+=np.isclose(states.ravel(),w.sr[g.day,j],rtol=0,atol=1e-10)
    np.testing.assert_allclose(charge,g.clean_cost,atol=1e-12)
    visits=np.array([d in ARMS[p] for p,d in zip(g.arm,g.day)])
    np.testing.assert_allclose(g.inspection,visits*(1 if fresh else 3)*w.trip/.9/1000)
    if fresh:
        np.testing.assert_array_equal(g.camera_rows,5*visits)
    else:
        assert (g.camera_rows<=np.where(g.arm.str.startswith('proxy_'),5,valid)*visits).all()
    # No-action online model must reproduce the archived predictions.
    raw=pd.read_parquet(MM/'runs/val-yolo-s498/predictions.parquet')
    for c,case in [('nominal','dry_nominal'),('gain','dry_gain_plus2pct')]:
        base=g.query("model==498 and arm=='none' and case==@c and day>=6")
        ref=raw.query("seed==@layout and case==@case").sort_values(['day','row'])
        np.testing.assert_allclose(base[[f'estimate_{j}' for j in range(1,N)]].values.ravel(),
                                   ref.power,rtol=0,atol=2e-6)
b=a.groupby(keys)[['gross','clean_cost','inspection','net','cleans','camera_rows']].sum().reset_index()
power=b[b.arm=='power'].set_index(keys[:-1]).net
b['delta']=b.net-b.set_index(keys[:-1]).index.map(power).to_numpy()
b['delta_double_inspection']=b.delta-b.inspection
b['delta_half_inspection']=b.delta+.5*b.inspection
out=Path('thesis/fresh-results' if fresh else 'thesis/results')
out.mkdir(exist_ok=True)
b.to_csv(out/'paired.csv',index=False)
layouts=b.groupby(['case','arm','layout']).mean(numeric_only=True).drop(columns='model')
layouts.to_csv(out/'layouts.csv')
means=layouts.groupby(level=[0,1]).mean()
means['min_layout_delta']=layouts.delta.groupby(level=[0,1]).min()
means['max_layout_delta']=layouts.delta.groupby(level=[0,1]).max()
means.to_csv(out/'summary.csv',float_format='%.6f')
(out/'inputs.json').write_bytes((root/'inputs.json').read_bytes())
print('PASS',len(a),'daily records',len(b),'arm-seasons')
print(means.loc[(slice(None),['power','p3_spread','p8_full','fixed']),['net','delta','min_layout_delta','max_layout_delta']].round(3))
