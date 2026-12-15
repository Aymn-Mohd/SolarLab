"""Prepare seed 100 viewer-only snapshots without editing frozen captures."""
import json
import os
from pathlib import Path
import numpy as np
from PIL import Image

SOURCE = Path('data/v1/100/dry')
ROOT = Path('data/dubai-preview' if os.environ.get('DUBAI_PREVIEW')=='1' else 'data/dubai')
TRACKS = ['none-45-12', 'night-45-12', 'night-46-12', 'none-60-12']
SKY = Path('assets/diffuse.exr').resolve()


def panel_texture(seed, key, sr):
    # Panel-local samples keyed by physical panel ID. Same grains on every date.
    row, panel = int(key[1:4]), int(key[6:])
    rng = np.random.default_rng([seed, row, panel])
    y,x = np.mgrid[:512,:256]
    def noise(n):
        return np.array(Image.fromarray(rng.random((2*n,n)).astype('f')).resize((256,512)))
    field = .45*rng.random(x.shape) + .32*noise(4) + .23*noise(30) - .28*(y/511)**7
    loss = 1-sr
    coverage = min(1, 1.6*loss)
    mask = field < np.quantile(field, coverage)
    alpha = mask*(.345+.5*loss)
    grid = (x%42<2)|(y%42<2)|(x%14==0)
    cells = np.where(grid[:,:,None],[105,122,138],[13,35,66])
    rgb = cells + alpha[:,:,None]*([184,155,112]-cells)
    return Image.fromarray(rgb.astype('uint8')), float(mask.mean())


def prepare(name):
    src = json.loads((SOURCE/name/'snapshot.json').read_text())
    assert src['seed']==100 and SKY.is_file()
    dest = ROOT/name
    dest.mkdir(parents=True,exist_ok=True)
    # A capture is publishable only after Isaac atomically replaces the marker.
    done = dest/'render.json'
    if done.exists():
        done.replace(dest/'render.previous.json')
    src['sky_file'] = str(SKY)
    src['materials'] = {}
    for key in src['panels']:
        row = int(key[1:4])
        state = src['states'][row]
        assert state['row']==row
        img,coverage = panel_texture(src['texture'],key,state['sr_true'])
        file = (dest/(key+'.png')).resolve()
        img.save(file)
        src['materials'][key] = str(file)
        state.update(coverage=coverage)
        state.pop('texture',None)
    (dest/'snapshot.json').write_text(json.dumps(src,indent=2))


if __name__=='__main__':
    for name in ['sweep0']+TRACKS:
        prepare(name)
        print(name,flush=True)
