from snap import *
import shutil
folder=snap(100,45)
a=json.loads((folder/'snapshot.json').read_text())
for j,sr in enumerate([1,.95,.90,.8,.7]):
    target=folder.parent/f'sweep{j}'
    target.mkdir(exist_ok=True)
    for state in a['states'][1:]:
        y,x=np.mgrid[:512,:256]
        rng=np.random.default_rng([a['texture'],state['row']])
        field=rng.random(x.shape)*.75+.25*np.asarray(Image.fromarray(rng.random((32,16)).astype('f')).resize((256,512)))-.16*(y/512)**6
        grid=(x%42<2)|(y%42<2)|(x%14==0)
        dark=np.where(grid[:,:,None],[105,122,138],[13,35,66])
        dust=field<np.quantile(field,(1-sr)*2.5)
        img=target/f"r{state['row']}.png"
        Image.fromarray(np.where(dust[:,:,None],[180,149,105],dark).astype('uint8')).save(img)
        state.update(texture=str(img.resolve()),sr_true=sr,coverage=dust.mean(),bin=1-sr,p_dc_soiled_w=sr*state['p_dc_clean_w'])
        for k in ['p_meas_w','p_ac_soiled_w','lost_kwh']:state.pop(k,None)
    save(target/'snapshot.json',a)
for name in ('repeat','shadow','light'):
    target=folder.parent/name;target.mkdir(exist_ok=True)
    shutil.copy(folder/'snapshot.json',target/'snapshot.json')
