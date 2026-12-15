import torch as t,numpy as np,sys
from pathlib import Path
from torch import nn
t.set_num_threads(3)
class GRU(nn.Module):
    def __init__(self):
        super().__init__();self.rnn=nn.GRU(2,12,batch_first=True);self.out=nn.Linear(12,1)
    def forward(self,x):return self.out(self.rnn(x)[0][:,-1]).flatten()
data=np.load('data/v3/fit.npz')
x=t.tensor(data['x']);y=t.tensor((data['y']-1)*10,dtype=t.float32)
members=[];check=[]
for seed in range(498,503):
    t.manual_seed(seed);model=GRU();opt=t.optim.Adam(model.parameters(),lr=.005)
    path=Path(f'runs/v3/gru{seed}.pt');start=0
    if path.exists():
        ck=t.load(path);model.load_state_dict(ck['net']);opt.load_state_dict(ck['opt']);t.set_rng_state(ck['rng']);start=ck['epoch']
    for epoch in range(start,20):
        for idx in t.randperm(len(x)).split(256):
            loss=nn.functional.smooth_l1_loss(model(x[idx]),y[idx],beta=.06)
            opt.zero_grad();loss.backward();opt.step()
        tmp=path.with_suffix('.tmp');t.save(dict(net=model.state_dict(),opt=opt.state_dict(),rng=t.get_rng_state(),epoch=epoch+1),tmp);tmp.replace(path)
    with t.no_grad():check.append(model(x[:200]).numpy()/10+1)
    print('trained',seed,flush=True);members.append(model.state_dict())
np.savez('v3/ensemble.npz',**{k:np.stack([a[k].numpy() for a in members]) for k in members[0]})
np.savez('runs/v3/parity.npz',expected=np.mean(check,0),x=x[:200].numpy())
