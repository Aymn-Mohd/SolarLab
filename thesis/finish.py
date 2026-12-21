"""Replay policy-specific fresh observations and audit all decisions and electricity."""
from fresh import *

def finish():
    ws=list(map(world,LAYOUTS))
    bank={day:json.loads((ROOT/f'obs{day}.json').read_text()) for day in DAYS}
    links=[x for day in DAYS for x in json.loads((ROOT/f'links{day}.json').read_text())]
    requested={(m,s,c,p,d):k for m,s,c,p,d,k in links}
    assert len(requested)==len(links)==10*4*4*(3+3+8)
    scenes={}
    layouts={s:json.loads((DATA/str(s)/'dry/done.json').read_text())['layout'] for s in LAYOUTS}
    for k in sorted(set(requested.values())):
        folder=RAW/k
        a=json.loads((folder/'snapshot.json').read_text())
        sr=np.array([r['sr_true'] for r in a['states']])
        d=int(k.split('-')[1])
        assert k==key(a['seed'],d,sr)
        assert all(r['layout_hash']==layouts[a['seed']] for r in a['states'])
        assert pd.Timestamp(a['time']).dayofyear==d+1 and pd.Timestamp(a['time']).hour==12
        for j in range(5):
            meta=json.loads((folder/f'{j:04}.json').read_text())
            assert meta['pose']==a['poses'][j] and meta['pose'][3]==j
        assert all(abs(r['p_dc_clean_w']*r['sr_true']-r['p_dc_soiled_w'])<1e-9 for r in a['states'])
        assert len(list(folder.glob('*.depth.npy')))==len(list(folder.glob('*.mask.npy')))==5
        crop=pd.read_parquet(folder/'crops.parquet')
        assert set(crop.row)==set(range(1,6)) and set(crop.seed)=={a['seed']}
        np.testing.assert_allclose(crop.sr,sr[crop.row],atol=1e-12,rtol=0)
        scenes[k]=dict(seed=a['seed'],day=d,crops=len(crop),seconds=json.loads((folder/'render.json').read_text())['seconds'])
    seen=set()
    def live(seed,d,c,p,m,sr,j):
        identity=(m,seed,c,p,d)
        k=requested[identity]
        assert k==key(seed,d,sr)
        seen.add(identity)
        return bank[d][k][str(m)][j-1]
    dest=ROOT/'ledgers'
    dest.mkdir(exist_ok=True)
    for m in MODELS:
        frame=simulate(ws,m,live)
        tmp=dest/f'{m}.part'
        frame.to_parquet(tmp,index=False)
        tmp.replace(dest/f'{m}.parquet')
    assert seen==set(requested)
    sources=[*Path('thesis').glob('*.py'),*Path('thesis').glob('*.sh'),Path('tools/render.py'),Path('tools/crops.py'),
             *ROOT.glob('obs*.json'),*ROOT.glob('links*.json'),*dest.glob('*.parquet'),MM/'weights/yolo26m_cls_dust.pt']
    sources.extend([Path('sim.py'),Path('v3/tuning.json'),Path('v3/farm.yaml'),*Path('solar').glob('*.py'),*sorted((MM/'solarfusion').glob('*.py'))])
    sources.extend(DATA/str(s)/'dry'/name for s in LAYOUTS for name in ['mission.json','hourly.parquet','daily_enriched.parquet','done.json']+[f'none-{d}-12/snapshot.json' for d in DAYS])
    sources.extend(MM/'runs'/f'val-yolo-s{m}'/name for m in MODELS for name in ['metrics.json','predictions.parquet','weights.pt'])
    base={}
    base.update({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    atomic(dest/'inputs.json',base)
    subprocess.run([sys.executable,'thesis/check.py',str(dest),'--fresh'],check=True)
    out=Path('thesis/fresh-results')
    a=pd.concat([pd.read_parquet(p) for p in sorted(dest.glob('*.parquet'))],ignore_index=True)
    washes=0
    for (m,s,c,p),g in a.groupby(['model','layout','case','arm']):
        dirty=np.zeros(5,bool)
        for row in g.sort_values('day').itertuples():
            if row.day==60:
                dirty[:]=False
            if row.camera_rows:
                washes+=int(dirty.sum())
            dirty|=np.array([getattr(row,f'wash_{j}') for j in range(1,6)])
    stats=dict(scenes=len(scenes),frames=5*len(scenes),crops=sum(r['crops'] for r in scenes.values()),
               camera_updates=len(seen)*5,post_clean_updates=washes,render_seconds=sum(r['seconds'] for r in scenes.values()))
    atomic(out/'audit.json',stats)
    pd.DataFrame.from_dict(scenes,orient='index').rename_axis('scene').to_csv(out/'scenes.csv')
    pd.DataFrame(links,columns=['model','layout','case','arm','day','scene']).to_csv(out/'links.csv',index=False)
    print(stats,flush=True)

if __name__=='__main__':
    finish()
