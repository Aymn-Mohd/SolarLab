from tools.power import *
import pytest
def test_choice():
    assert choose(np.array([1,.9,.83,.81]),'night',0,cfg['policy'])==[3,2]
def test_alt(tmp_path):
    c=copy.deepcopy(sim.DEFAULT);c['farm'].update(rows=4,panels_per_row=8);c['rover'].update(cfg['alternate'])
    m=trajectory(c,sim.layout(c,sim.streams(101)[0])[2])
    assert m['feasible'];save(tmp_path/'alternate.json',m)
    c['farm']['row_pitch_m']=1
    with pytest.raises(ValueError):sim.layout(c,sim.streams(101)[0])
def test_headlands():
    m=json.loads((D/'100/dry/mission.json').read_text())
    assert m['poses'][0][3]==m['poses'][-1][3]==-1
    assert m['poses'][-1][-1]==m['time_s']
@pytest.mark.parametrize('seed,case', [(0,'dry'),('0','ordinary'),(100,'../0'),(999,'dry')])
def test_seal(tmp_path,seed,case):
    with pytest.raises(ValueError):
        generate(seed,case,tmp_path)
    assert not list(tmp_path.iterdir())
