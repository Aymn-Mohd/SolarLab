from .io import *
from PIL import Image
def snapshot(path,policy,day,hour):
    card=json.loads((path/'run_card.json').read_text());c=card['config']
    a=json.loads((path/'mission.json').read_text())
    if not a['full_patrol_feasible']:raise ValueError('battery reserve')
    def load(k):return pd.read_parquet(path/policy/(k+'.parquet'))
    h=load('sensors').merge(load('truth'),on=['time','row','seed','layout_hash','policy'],validate='one_to_one')
    h=h[(h.time.dt.normalize()==h.time.min().normalize()+pd.Timedelta(days=day))&(h.time.dt.hour==hour)].sort_values('row')
    if not len(h) or h.elevation.min()<10:raise ValueError('invalid illumination')
    out=path/f'{policy}-{day}-{hour}';out.mkdir(exist_ok=True)
    states=json.loads(h.to_json(orient='records',date_format='iso',double_precision=15))
    y,x=np.mgrid[:512,:256]
    grad=.16*(y/512)**6
    grid=(x%42<2)|(y%42<2)|(x%14==0)
    dark=np.where(grid[:,:,None],[105,122,138],[13,35,66])
    for state in states:
        rng=np.random.default_rng([card['texture'],state['row']])
        field=rng.random(x.shape)*.75+.25*np.asarray(Image.fromarray(rng.random((32,16)).astype('f')).resize((256,512)))-grad
        loss=1-state['sr'];dust=field<np.quantile(field,loss*2.5)
        file=out/f"r{state['row']}.png";Image.fromarray(np.where(dust[:,:,None],[180,149,105],dark).astype('uint8')).save(file)
        state.update(texture=str(file.resolve()),coverage=dust.mean(),bin=loss,sr_true=state['sr'],p_meas_w=state['meter_w'])
    a.update(farm=farm(c)['farm'],panels=json.loads((path/'layout.json').read_text()),terrain=c['environment']['terrain'],states=states,time=h.time.iloc[0].isoformat(),seed=c['seed'],layout=card['layout_hash'])
    write(out/'snapshot.json',a);return out
