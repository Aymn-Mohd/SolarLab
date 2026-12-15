import argparse,sys,subprocess,tempfile,hashlib
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from tools.power import *
stage=argparse.ArgumentParser()
stage.add_argument('--stage',choices=['dev','validation'],default='dev')
group=stage.parse_args().stage
file=R/(group+'-checks.json')
prev=json.loads(file.read_text()) if file.exists() else {}
checks={}
def gate(k,v,limit,ok,path,action='Inspect failing fixture',kind='engineering'):
    status=('BLOCKED' if ok is None else 'PASS' if ok else 'FAIL')
    checks[k]=dict(observed=v,threshold=limit,status=status,evidence=str(path),next_action='retain' if ok else action,category=kind,previous=prev.get(k,{}).get('status'))
def run():
    b=Path('.baseline/results/checks.json')
    for k,v in json.loads(b.read_text())['gates'].items():
        if k.startswith('G-') or k.endswith('rows'):gate(k,v,'1e-9' if k=='G-A1' else 'baseline pass',v['passed'] and v.get('mission_ok',True),b)
    with tempfile.TemporaryDirectory() as temp:
        hashes=[]
        for i in range(2):
            dest=Path(temp)/str(i)
            subprocess.run([sys.executable,'-c',f'from tools.power import *;generate(100,"dry",Path("{dest}"))'],check=True,env={**os.environ,'PYTHONPATH':str(Path.cwd())},stdout=subprocess.DEVNULL)
            hashes.append([hashlib.sha256((dest/'100/dry'/f).read_bytes()).hexdigest() for f in ('daily.parquet','hourly.parquet')])
        gate('paired process replay',hashes,'identical',hashes[0]==hashes[1],'tools/power.py')
    ids=sum(splits.values(),[])
    layouts=[json.loads((D/str(i)/'dry/done.json').read_text())['layout'] for i in ids if (D/str(i)/'dry/done.json').exists()]
    gate('split',len(set(layouts)),'unique layouts and parents, sealed test',len(set(layouts))==len(ids)==len(set(ids)) and min(ids)>=100,R/'splits.json')
    for seed in splits[group]:
        for case in ['dry','ordinary']:
            path=D/str(seed)/case
            h=pd.read_parquet(path/'hourly.parquet');a=pd.read_parquet(path/'daily.parquet')
            m=json.loads((path/'mission.json').read_text())
            tag=f'{seed}-{case} '
            common=['time','row','poa_wm2','rain_mm','meter_factor','t_cell_c']
            arms=[x[common].reset_index(drop=True) for _,x in h.groupby('policy')]
            gate(tag+'weather/noise',len(arms),'3 identical',len(arms)==3 and all(x.equals(arms[0]) for x in arms),path)
            err=abs(h.p_dc_clean_w*h.sr_true-h.p_dc_soiled_w).max()
            gate(tag+'DC',err,1e-9,err<=1e-9,path)
            wh=sum(m[k+'_wh'] for k in ['drive','idle','payload'])
            gate(tag+'battery',wh,'feasible and error <=1e-9',m['feasible'] and abs(wh-m['e_total_wh'])<1e-9,path)
            none=a[a.policy=='none'];night=a[a.policy=='night']
            gate(tag+'no action',none.net_kwh.abs().sum(),0,none.net_kwh.abs().sum()==0,path)
            bad=(a.groupby(['policy','row']).night_action.shift(fill_value=False)!=a.applied).sum()
            gate(tag+'timing',int(bad),0,bad==0,path)
            if case=='dry':
                x=none[none.row==1].sr_true.values
                gate(tag+'event',float(x[44]-x[45]),'>=.08 and reset day 60',x[44]-x[45]>=.08 and x[60]==1,path)
                gate(tag+'recovery',night.net_kwh.sum(),'>0',night.net_kwh.sum()>0,path)
    for case,metrics in json.loads((R/(group+'.json')).read_text()).items():
        for model,v in metrics['total'].items():gate(case+' '+model,v,'MAE <=2 pp, coverage >=.90',v['mae']<=2 and v['coverage']>=.9,R/(group+'.json'),'report research miss','research')
    if group=='validation' and (R/'gain-stress.json').exists():
        for model,v in json.loads((R/'gain-stress.json').read_text())['total'].items():
            gate('gain shift '+model,v,'MAE <=2 pp, coverage >=.90',v['mae']<=2 and v['coverage']>=.9,R/'gain-stress.json','report systematic bias','research')
    tests=subprocess.run([sys.executable,'-m','pytest','-q','test_sim.py','tools/test_power.py','tools/test_regression.py'],capture_output=True,text=True)
    (R/'tests.log').write_text(tests.stdout+tests.stderr)
    gate('regressions',tests.returncode,0,tests.returncode==0,R/'tests.log')
    visual=R/'visual.json'
    info=json.loads(visual.read_text()) if visual.exists() else {}
    for name in ['mapping','depth','dimensions','stale','joins','repeat','shadow','lighting','contrast','brightness']:
        v=info.get(name,{})
        gate(name,v.get('value'),v.get('limit','required'),v.get('ok'),visual,'run visual QA','research' if name=='brightness' else 'engineering')
try:run()
except Exception as e:
    import traceback
    traceback.print_exc();gate('execution',str(e),'no exception',False,file)
save(file,checks)
lines=[f"{k} {v['previous']} -> {v['status']} | {str(v['observed'])[:150]} | {v['threshold']} | {v['evidence']} | {v['next_action']}" for k,v in checks.items()]
file.with_suffix('.md').write_text('\n\n'.join(lines));print('\n'.join(lines))
sys.exit(int(any(v['status']!='PASS' and v['category']=='engineering' for v in checks.values())))
