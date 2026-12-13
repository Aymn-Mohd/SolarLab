from tools.power import *
from PIL import Image
def snap(seed,day,policy='none',hour=12):
    path=D/str(seed)/'dry'
    h=pd.read_parquet(path/'hourly.parquet')
    h=h[(h.policy==policy)&(h.time.dt.dayofyear==day+1)&(h.time.dt.hour==hour)]
    assert h.elevation.min()>10
    info=json.loads((path/'done.json').read_text())
    a=json.loads((path/'mission.json').read_text())
    assert a['feasible']
    a.update(farm=cfg['farm'],panels=json.loads((path/'source/layout.json').read_text()),states=json.loads(h.to_json(orient='records',date_format='iso',double_precision=15)),time=h.time.iloc[0].isoformat(),**info)
    folder=path/f'{policy}-{day}-{hour}'
    folder.mkdir(exist_ok=True)
    for state in a['states']:
        y,x=np.mgrid[:512,:256]
        rng=np.random.default_rng([info['texture'],state['row']])
        field=rng.random(x.shape)*.75+.25*np.asarray(Image.fromarray(rng.random((32,16)).astype('f')).resize((256,512)))-.16*(y/512)**6
        grid=(x%42<2)|(y%42<2)|(x%14==0)
        dark=np.where(grid[:,:,None],[105,122,138],[13,35,66])
        loss=1-state['sr_true']
        dust=field<np.quantile(field,loss*2.5)
        tex=np.where(dust[:,:,None],[180,149,105],dark)
        file=folder/f"r{state['row']}.png"
        Image.fromarray(tex.astype('uint8')).save(file)
        state.update(texture=str(file.resolve()),coverage=dust.mean(),bin=loss)
    save(folder/'snapshot.json',a)
    return folder
if __name__=='__main__':print(snap(*map(int,sys.argv[1:3]),*sys.argv[3:4]))
