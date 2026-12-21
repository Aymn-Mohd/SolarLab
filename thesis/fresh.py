from experiment import *
from functools import lru_cache
from PIL import Image
import subprocess, shutil
ROOT=Path('runs/fresh')
RAW=Path('data/fresh')
DAYS=SCHEDULES['p8_full']
MODELS=range(498,508)

def atomic(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,allow_nan=False))
    tmp.replace(path)

@lru_cache(None)
def material(texture,row):
    y,x=np.mgrid[:512,:256]
    rng=np.random.default_rng([texture,row])
    field=rng.random(x.shape)*.75+.25*np.asarray(Image.fromarray(rng.random((32,16)).astype('f')).resize((256,512)))-.16*(y/512)**6
    grid=(x%42<2)|(y%42<2)|(x%14==0)
    return field,np.where(grid[:,:,None],[105,122,138],[13,35,66])

def snapshot(seed,day,sr,path):
    src=DATA/str(seed)/'dry'/f'none-{day}-12'
    a=json.loads((src/'snapshot.json').read_text())
    assert a['seed']==seed and len(sr)==6 and sr[0]==1 and min(sr)>=.7
    path.mkdir(exist_ok=True,parents=True)
    a['poses']=[min((p for p in a['poses'] if p[3]==i),key=lambda p:abs(p[0]-7)) for i in range(5)]
    a.pop('totals',None)
    for j,state in enumerate(a['states']):
        field,dark=material(a['texture'],j)
        loss=1-sr[j]
        dust=field<np.quantile(field,loss*2.5)
        file=path/f'r{j}.png'
        Image.fromarray(np.where(dust[:,:,None],[180,149,105],dark).astype('uint8')).save(file)
        dc=state['p_dc_clean_w']*sr[j]
        ac=float(pvlib.inverter.pvwatts(dc,6840,.96))
        for key in ['p_meas_w','applied','meter_factor']:
            state.pop(key,None)
        state.update(policy='shared_scene',sr_true=sr[j],p_dc_soiled_w=dc,p_ac_soiled_w=ac,
                     lost_kwh=(state['p_ac_clean_w']-ac)/1000,texture=str(file.resolve()),coverage=dust.mean(),bin=loss)
    atomic(path/'snapshot.json',a)

def key(seed,day,sr):
    return f'{seed}-{day}-'+hashlib.sha256(np.round(sr,12).tobytes()).hexdigest()[:20]

def prepare(day):
    pending={}
    links=[]
    bank={d:json.loads((ROOT/f'obs{d}.json').read_text()) for d in DAYS if d<day}
    def live(seed,d,c,p,m,sr,j):
        k=key(seed,d,sr)
        if j:
            return bank[d][k][str(m)][j-1]
        pending.setdefault(k,(seed,sr.copy()))
        links.append([m,seed,c,p,d,k])
    ws=list(map(world,LAYOUTS))
    for m in MODELS:
        simulate(ws,m,live,day)
    atomic(ROOT/f'links{day}.json',links)
    for k,(seed,sr) in pending.items():
        path=RAW/k
        if not (path/'snapshot.json').exists():
            snapshot(seed,day,sr,path)
    print('prepared',day,len(pending),flush=True)

if __name__=='__main__':
    prepare(int(sys.argv[1]))
