"""Run the multi-hour model without a training stack. Inputs are one row at one hour."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]/'runs/v3'
def infer(files,parameters):
    images=[]
    for path in files:
        with Image.open(path) as im:
            if im.size!=(224,224):raise ValueError('provide 224 x 224 masked glass crops')
            images.append(np.asarray(im.convert('RGB').resize((64,64)),dtype=np.float32)/255)
    x=np.stack(images)
    for i in (0,2,4):
        w=parameters[f'layers.{i}.weight']
        b=parameters[f'layers.{i}.bias']
        k=w.shape[-1];pad=k//2
        windows=np.lib.stride_tricks.sliding_window_view(np.pad(x,((0,0),(pad,pad),(pad,pad),(0,0))),(k,k),axis=(1,2))[:,::2,::2]
        patches=windows.reshape(*windows.shape[:3],-1)
        x=np.maximum(patches@w.reshape(len(b),-1).T+b,0)
    return 1-(x.mean((1,2))@parameters['layers.8.weight'].T+parameters['layers.8.bias']).ravel()
def predict(files,hour,ratio=None):
    with np.load(ROOT/'grid-portable.npz',allow_pickle=False) as weights:
        image=float(np.concatenate([infer(files[i:i+32],weights) for i in range(0,len(files),32)]).mean())
    params=json.loads((ROOT/'grid-cal.json').read_text())[str(hour)]
    if ratio is not None and (not np.isfinite(ratio) or ratio<0):raise ValueError('invalid normalized meter ratio')
    w=params['power_weight'];estimate=image if ratio is None else w*ratio+(1-w)*image
    half=params['half']['image' if ratio is None else 'fusion']
    return dict(n=len(files),image_sr=image,power_ratio=ratio,estimate=estimate,empirical_band=[estimate-half,estimate+half])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('crops',type=Path,nargs='+')
    p.add_argument('--hour',choices=[9,12,15],required=True,type=int)
    p.add_argument('--ratio',type=float)
    a=p.parse_args();print(json.dumps(predict(a.crops,a.hour,a.ratio),indent=2))
