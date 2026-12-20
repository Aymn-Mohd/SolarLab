from solar.io import *
from solar.hardware import ingest
from solar.study import exact
import pytest,subprocess,os
def test_fixture(tmp_path):
    report=ingest(ROOT/'v3/synthetic.csv',BASE,tmp_path/'cal')
    assert report['battery_wh']==pytest.approx(2.4) and report['median_isc_sr']==pytest.approx(.9)
    c=yaml.safe_load((tmp_path/'cal/calibrated.yaml').read_text())
    assert c['rover']['speed_mps']==.5
    export(c,'weekly',tmp_path/'calrun');reload(tmp_path/'calrun')
def test_independence():
    w=World(BASE);c=copy.deepcopy(BASE);c['environment']['meter_sd']=.15
    v=World(c);assert v.layout==w.layout
    np.testing.assert_array_equal(v.inc,w.inc);np.testing.assert_array_equal(v.g,w.g)
    assert not np.array_equal(v.factor,w.factor)
    c=copy.deepcopy(BASE);c['dust']['event_loss']=0
    v=World(c);assert v.layout==w.layout and v.trajectory()==w.trajectory()
    np.testing.assert_array_equal(v.factor,w.factor);np.testing.assert_array_equal(v.g,w.g)
    assert not np.array_equal(v.inc,w.inc)
def test_intervention():
    w=World(BASE);a=run(w,'weekly',True);b=run(w,'none',True)
    assert a['inspections'] and a['cleans'] and a['meter_kwh']>0
    k,i=np.argwhere(a['clean'])[0]
    np.testing.assert_array_equal(a['sr'][:k+1],b['sr'][:k+1])
    assert a['sr'][k+1,i]>b['sr'][k+1,i]
    assert not a['clean'][-1].any() and not a['clean'][:,0].any()
    assert abs(sum(j['meter_wh'] for j in a['actions'])/1000-a['meter_kwh'])<1e-9
    assert b['net_kwh']==0
    w.scale[80:]=0;w.inc[80:]=.2
    np.testing.assert_array_equal(run(w,'weekly',True)['clean'][:80],a['clean'][:80])
def test_constrained():
    c=copy.deepcopy(BASE);c['rover']['battery_wh']=.01
    assert run(World(c),'weekly')['meter_kwh']==0
    c=copy.deepcopy(BASE);c['service']['max_s']=.1
    assert run(World(c),'price')['cleans']==0
def test_limits():
    c=copy.deepcopy(BASE);c['environment'].update(inverter_ratio=.65,export_fraction=.5)
    w=World(c);a=run(w,'threshold',True)
    assert a['clip'].any() and a['cur'].any() and a['ac'].max()<=w.limit
    assert np.all(a['dc']<=w.clean[:,:,None]) and np.all(a['ac']<=w.clean_ac[:,:,None]+1e-9)
def test_optimum():
    c=scenario(1599,'event',3);c['days']=4;c['service']['max_rows']=1;c['dust'].update(event_day=1,event_loss=.16)
    w=World(c);v,actions,count=exact(w)
    assert count==27 and v>0
    assert all(run(w,p)['net_kwh']<=v+1e-9 for p in POLICIES)
def test_invalid():
    with pytest.raises(ValueError):World(scenario(2))
    c=copy.deepcopy(BASE);c['farm']['row_pitch_m']=1
    with pytest.raises(ValueError):World(c)
def test_replay(tmp_path):
    checks=[]
    for name in ['a','b']:
        p=tmp_path/name
        subprocess.run([sys.executable,'-m','solar','run',str(p),'--seed','1570'],check=True)
        reload(p);checks.append(json.loads((p/'checksums.json').read_text()))
    assert checks[0]==checks[1]

def test_incomplete_manifest_and_shifted_charge(tmp_path):
    p=tmp_path/'review'
    export(BASE,'weekly',p)
    manifest=p/'checksums.json'
    hashes=json.loads(manifest.read_text())
    write(manifest,{})
    with pytest.raises(ValueError,match='inventory'):
        reload(p)
    name='weekly/ledger.parquet'
    ledger=pd.read_parquet(p/name)
    ledger['charge_kwh']=np.roll(ledger.charge_kwh,1)
    ledger.to_parquet(p/name,index=False)
    hashes[name]=digest(p/name)
    write(manifest,hashes)
    with pytest.raises(AssertionError):
        reload(p)
