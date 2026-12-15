import pytest,pandas as pd
from solar.hardware import BASE,ROOT,ingest

@pytest.mark.parametrize('case',['nonterminal','partial','clock','multiple'])
def test_bad_log(tmp_path,case):
    a=pd.read_csv(ROOT/'v3/synthetic.csv')
    if case=='nonterminal':a.loc[1,'charger_wh']=.1
    if case=='partial':
        a.loc[3,'charger_wh']=10
        a=pd.concat([a,a.assign(run='missing',charger_wh=0)])
    if case=='clock':a.loc[2,'time']=None
    if case=='multiple':
        a.loc[0,'mode']='inspect'
    a.to_csv(tmp_path/'bad.csv',index=False)
    with pytest.raises(ValueError):ingest(tmp_path/'bad.csv',BASE,tmp_path/'out')
