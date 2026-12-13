from pathlib import Path
import torch as t,numpy as np,pandas as pd,json,sys
from PIL import Image
from torch import nn
R=Path('runs/v1');D=Path('data/v1')
t.manual_seed(498);t.set_num_threads(4)
class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers=nn.Sequential(nn.Conv2d(3,12,5,2,2),nn.ReLU(),nn.Conv2d(12,24,3,2,1),nn.ReLU(),nn.Conv2d(24,32,3,2,1),nn.ReLU(),nn.AdaptiveAvgPool2d(1),nn.Flatten(),nn.Linear(32,1))
    def forward(self,x):return 1-self.layers(x).flatten()
model=Model()
def tensor(f):
    with Image.open(f) as im:return np.array(im.convert('RGB').resize((64,64)),dtype='f').transpose(2,0,1)/255
def load(split):
    sets={'train':[200,201,202],'validation':[300,301],'dev':[100]}
    frames=[]
    for seed in sets[split]:
        for day in [44,45,60]:
            folder=D/str(seed)/'dry'/f'none-{day}-12'
            assert (folder/'.done').exists()
            a=pd.read_parquet(folder/'crops.parquet')
            assert set(a.seed)=={seed} and a.usable.all()
            frames.append(a)
    a=pd.concat(frames,ignore_index=True)
    x=t.from_numpy(np.stack([tensor(f) for f in a.file]))
    a['brightness']=x.sum((1,2,3)).numpy()/(3*(x.sum(1)>0).sum((1,2)).numpy())
    return a,x
file=R/'cnn.pt'
if sys.argv[1]=='fit':
    a,x=load('train');y=t.tensor(a.sr.values,dtype=t.float32)
    coef=np.polyfit(a.brightness,a.sr,1).tolist()
    optimizer=t.optim.Adam(model.parameters(),lr=.002)
    start=0
    if file.exists():
        ck=t.load(file);model.load_state_dict(ck['model']);optimizer.load_state_dict(ck['opt']);t.set_rng_state(ck['rng']);start=ck['epoch']
    for epoch in range(start,10):
        for b in t.randperm(len(x)).split(64):
            loss=nn.functional.l1_loss(model(x[b]),y[b]);optimizer.zero_grad();loss.backward();optimizer.step()
        print(epoch+1,float(loss.detach()),flush=True)
        t.save(dict(model=model.state_dict(),opt=optimizer.state_dict(),epoch=epoch+1,rng=t.get_rng_state(),mean=float(y.mean()),coef=coef,preprocess='RGB 64x64 float /255, CHW'),R/'cnn.tmp')
        (R/'cnn.tmp').replace(file)
    print('fit crops',len(a))
    sys.exit()
ck=t.load(file);model.load_state_dict(ck['model']);model.eval()
with t.no_grad():
    if sys.argv[1]=='predict':
        print(model(t.from_numpy(tensor(sys.argv[2]))[None]).item());sys.exit()
    group=sys.argv[1];a,x=load(group)
    a['cnn']=t.cat([model(z) for z in x.split(64)]).numpy()
a['mean']=ck['mean'];a['linear']=np.polyval(ck['coef'],a.brightness)
def scores(z):
    def stats(err):return dict(n=len(err),mae=abs(err).mean(),bias=err.mean(),rmse=np.sqrt((err**2).mean()))
    return {k:stats(100*(z[k]-z.sr)) for k in ('cnn','mean','linear')}
result=dict(total=scores(a),layouts={str(k):scores(z) for k,z in a.groupby('seed')},row_day=scores(a.groupby(['seed','row','timestamp']).mean(numeric_only=True)))
print(result);(R/f'cnn-{group}.json').write_text(json.dumps(result,indent=2))
a.to_parquet(D/f'cnn-{group}.parquet',index=False)
