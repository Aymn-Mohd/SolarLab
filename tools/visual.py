from tools.power import *
from PIL import Image
base=D/'100/dry';main=base/'none-45-12'
checks={}
def gate(k,v,limit,ok):checks[k]=dict(value=v,limit=limit,ok=bool(ok))
def rgb(folder,i=8):return np.array(Image.open(folder/f'{i:04}.png')).astype('f')
def mask(folder,i=8):
    ids=json.loads((folder/f'{i:04}.json').read_text())['ids']
    a=np.load(folder/f'{i:04}.mask.npy')
    paths=[ids.get(str(n),'') for n in np.unique(a)]
    visible=[p for p in paths if p.endswith('/glass')]
    assert len(set(visible))==len(visible)
    return np.isin(a,[int(n) for n,p in ids.items() if p.endswith('/glass') and 'r001_' in p])
diff=[];valid=0
for i in range(20):
    im=rgb(main,i);d=np.load(main/f'{i:04}.depth.npy');m=mask(main,i)
    assert m.any() and im.shape==(480,640,3) and d.shape==m.shape==im.shape[:2]
    valid+=int(np.sum(~np.isfinite(d[m])|(d[m]<=0)))
    diff.append(np.abs(im-rgb(base/'repeat',i)))
gate('mapping',20,'20 unambiguous maps',True);gate('depth',valid,'0 invalid',valid==0)
gate('dimensions',list(im.shape),'480x640x3',True)
gate('repeat',dict(max=float(np.max(diff)),mean=float(np.mean(diff))),'report absolute pixel differences',np.isfinite(diff).all())
delta=float(abs(rgb(main)-rgb(main,12)).mean())
gate('stale',delta,'two distinct poses change RGB and masks',delta>0 and not np.array_equal(mask(main),mask(main,12)))
im=rgb(base/'shadow');y,x=np.where(im.mean(2)<60)
heading=np.degrees(np.arctan2(x.mean()-319.5,239.5-y.mean()))%360
gate('shadow',heading,'315 +/-5 deg',abs(heading-315)<=5)
def linear(x):
    x=x/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
m=mask(base/'sweep0')
ref=linear(rgb(base/'sweep0')[m]).mean(1)
grid=ref>np.quantile(ref,.85);cell=ref<np.quantile(ref,.5)
rows=[]
for j in range(5):
    folder=base/f'sweep{j}'
    state=json.loads((folder/'snapshot.json').read_text())['states'][1]
    img=linear(rgb(folder)[m]);v=img.mean(1)
    rows.append(dict(sr=state['sr_true'],coverage=state['coverage'],clean=state['p_dc_clean_w'],dirty=state['p_dc_soiled_w'],mean=float(v.mean()),linear_rgb=img.mean(0).tolist(),contrast=float(v[grid].mean()-v[cell].mean()),saturated=float((img>=1).mean())))
save(R/'sweep.json',rows)
df=pd.DataFrame(rows);print(df.to_string())
gate('contrast',df.contrast.tolist(),'strictly falling, coverage rising, <1% saturation',(np.diff(df.contrast)<0).all() and (np.diff(df.coverage)>0).all() and df.saturated.max()<.01)
gate('brightness',df['mean'].tolist(),'strictly decreasing',(np.diff(df['mean'])<0).all())
levels=[float(rgb(base/f'none-45-{h}')[m].mean()) for h in [9,12,15]]
gate('lighting',levels,'3 distinct means',len(set(levels))==3)
bad=0;count=0
for f in D.glob('*/dry/*/crops.parquet'):
    c=pd.read_parquet(f)
    h=pd.read_parquet(f.parents[1]/'hourly.parquet')
    c['time']=pd.to_datetime(c.timestamp,utc=True).dt.tz_convert('Asia/Dubai')
    keys=['scenario','policy','seed','layout_hash','row','time']
    joined=c.merge(h[keys+['sr_true','p_meas_w']],on=keys,how='left',validate='many_to_one',suffixes=('','_h'))
    bad+=int((~np.isclose(joined.sr,joined.sr_true_h,atol=1e-12,rtol=0)|~np.isclose(joined.p_meas_w,joined.p_meas_w_h,atol=1e-9,rtol=0)).sum())
    count+=len(c)
gate('joins',dict(bad=bad,crops=count),'exactly one matching state',bad==0 and count>0)
save(R/'visual.json',checks);print(checks)
