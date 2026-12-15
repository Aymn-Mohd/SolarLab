"""Commit only complete v1 captures after checking every sensor and every supervised join."""
from solar.io import *
import shutil,zipfile,os
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
home=Path('data/v3/SolarLab-0.3')
raw=Path('data/v1')
splits=json.loads(Path('runs/v1/splits.json').read_text())
split={seed:key for key,values in splits.items() for seed in values}
assert len(split)==sum(map(len,splits.values()))==29 and min(split)>=100
key=['seed','layout_hash','scenario','policy','row','time']
def tables(seed):
    out=home/'power'/str(seed);out.mkdir(parents=True,exist_ok=True)
    h,d=[pd.concat([pd.read_parquet(raw/str(seed)/c/f'{k}.parquet') for c in ['ordinary','dry']],ignore_index=True) for k in ['hourly','daily_enriched']]
    assert len(h)==103680 and len(d)==4320 and h.seed.eq(seed).all() and h.layout_hash.nunique()==1
    assert not h.duplicated(key).any() and not d.duplicated(key[:-1]+['day']).any()
    np.testing.assert_allclose(h.p_dc_soiled_w,h.p_dc_clean_w*h.sr_true,atol=1e-9,rtol=0)
    np.testing.assert_allclose(h.lost_kwh,(h.p_ac_clean_w-h.p_ac_soiled_w)/1000,atol=1e-9,rtol=0)
    obs=['poa_wm2','t_cell_c','p_meas_w','rain_mm','wash','applied','p_pred_w','elevation','azimuth','dni','dhi','clipping','curtailment','shade_risk','eligible']
    for k,x in [('sensors',h[key+obs]),('truth',h.drop(columns=obs)),('daily_outcomes',d)]:
        x.to_parquet(out/(k+'.parquet'),index=False,compression='zstd')
    for name in ['mission.json','source/layout.json']:shutil.copy(raw/str(seed)/'dry'/name,out/Path(name).name)
    return [seed,split[seed],h.layout_hash.iloc[0],len(h),len(d)]
def sha(b):return hashlib.sha256(b).hexdigest()
def shard(rel):
    src=raw/rel;seed=int(rel.split('/')[0]);a=json.loads((src/'snapshot.json').read_text())
    assert (src/'.done').exists() and a['seed']==seed
    tag=rel.replace('/','_');out=home/'images'/tag;out.mkdir(parents=True,exist_ok=True)
    file=out/'sensors.zip'
    if (out/'verified.json').exists():
        v=json.loads((out/'verified.json').read_text())
        assert v['sha256']==digest(file)
        return v
    labels=list(map(json.loads,(src/'labels.jsonl').read_text().splitlines()));poses=np.loadtxt(src/'poses.tum')
    assert len(labels)==len(poses)==len(a['poses'])==229
    c=pd.read_parquet(src/'crops.parquet')
    assert len(c)>0 and not c.duplicated(['frame','panel']).any()
    c['time']=pd.to_datetime(c.timestamp,utc=True).dt.tz_convert('Asia/Dubai')
    h=pd.read_parquet(src.parent/'hourly.parquet')
    joined=c.merge(h[key+['sr_true','p_meas_w']],on=key,how='left',validate='many_to_one')
    assert np.allclose(joined.sr,joined.sr_true_y,atol=1e-12,rtol=0)
    assert np.allclose(joined.p_meas_w_x,joined.p_meas_w_y,atol=1e-9,rtol=0)
    assert set(c.sequence)=={rel} and set(c.timestamp)=={a['time']}
    index=[];seen=set();crop_hash={};excluded=0
    with zipfile.ZipFile(out/'building.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        z.write(src/'poses.tum','optical.tum')
        for i,l in enumerate(labels):
            stem=f'{i:04}'
            meta=json.loads((src/(stem+'.json')).read_text())
            assert l['frame']==i and meta['pose']==a['poses'][i] and poses[i,0]==l['seconds'] and l['time']==a['time']
            assert np.allclose(poses[i,1:4],[l['x'],l['y'],.6]) and abs(l['wh']-85*l['seconds']/3600)<1e-9
            image=src/(stem+'.png');img=np.asarray(Image.open(image))
            mask=np.load(src/(stem+'.mask.npy'));depth=np.load(src/(stem+'.depth.npy'))
            assert img.shape==(480,640,3) and depth.dtype==np.float32 and mask.shape==depth.shape==img.shape[:2]
            fp=sha(image.read_bytes());assert fp not in seen;seen.add(fp)
            ids=meta['ids'];present,areas=np.unique(mask,return_counts=True)
            glass={int(j):ids[str(j)].split('/')[-2] for j in present if ids.get(str(j),'').endswith('/glass')}
            assert len(glass)==len(set(glass.values()))==len(l['panels'])
            counts=dict(zip(present,areas))
            for panel in l['panels']:
                idx=panel['instance'];assert glass[idx]==panel['panel'] and counts[idx]==panel['area']
                assert abs(a['states'][panel['row']]['sr_true']-panel['sr'])<1e-12
                excluded+=int(not panel['usable'])
                panel.pop('sr')
            valid=np.isin(mask,list(glass));assert np.isfinite(depth[valid]).all() and (depth[valid]>0).all()
            z.write(image,stem+'.png',compress_type=zipfile.ZIP_STORED)
            for ext in ['.mask.npy','.depth.npy']:z.write(src/(stem+ext),stem+ext)
            z.writestr(stem+'.json',json.dumps(dict(**l,ids=ids)))
            index.append(dict(seed=seed,split=split[seed],sequence=rel,frame=i,seconds=l['seconds'],time=pd.Timestamp(a['time']),sha256=fp,wh=l['wh'],corridor=l['corridor'],x=l['x'],y=l['y'],yaw=l['heading']))
        for row in c.itertuples():
            path=Path(row.file);assert path.parent==src/'crops'
            with Image.open(path) as im:assert im.size==(224,224);im.verify()
            crop_hash[path.name]=sha(path.read_bytes());z.write(path,'crops/'+path.name,compress_type=zipfile.ZIP_STORED)
    c['member']=c.file.map(lambda x:'crops/'+Path(x).name)
    c['sha256']=c.file.map(lambda x:crop_hash[Path(x).name])
    c[key+['sequence','frame','panel','member','sha256','seconds','instance','area','bbox','angle','visibility']].to_parquet(out/'crops.parquet',index=False)
    c[key+['frame','panel','bin','coverage','sr']].to_parquet(out/'appearance_truth.parquet',index=False)
    pd.DataFrame(index).to_parquet(out/'frames.parquet',index=False)
    (out/'building.zip').replace(file)
    with zipfile.ZipFile(file) as z:assert z.testzip() is None
    v=dict(seed=seed,split=split[seed],sequence=rel,frames=len(labels),crops=len(c),excluded=excluded,row_days=c.row.nunique(),sha256=digest(file))
    write(out/'verified.json',v);print('verified',rel,len(c),flush=True)
    return v
def sequences():
    for seed in [100,201,202,300,301,200]:
        for day in ([10,25,44,45,52,60,85,110] if seed==200 else [44,45,60]):
            for hour in ([9,12,15] if seed==200 else [12]):
                yield f'{seed}/dry/none-{day}-{hour}'
    yield '100/dry/night-45-12';yield '100/dry/night-46-12'
def audit(records):
    pd.DataFrame(records).to_csv(home/'sequences.csv',index=False)
    results={}
    for name in ['frames','crops']:
        items=[]
        for rec in records:
            path=home/'images'/rec['sequence'].replace('/','_')
            x=pd.read_parquet(path/f'{name}.parquet');x['split']=rec['split'];items.append(x)
        a=pd.concat(items);cross=int((a.groupby('sha256').split.nunique()>1).sum())
        results[name]=dict(n=len(a),duplicates=int(a.sha256.duplicated().sum()),across_splits=cross)
        assert cross==0
    write(home/'audit.json',results);print(results)
if __name__=='__main__':
    home.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(4) as p:
        b=pd.DataFrame(p.map(tables,split),columns=['seed','split','layout','hourly','daily'])
        assert b.layout.nunique()==29
        b.to_csv(home/'splits.csv',index=False)
        audit(list(p.map(shard,sequences())))
