import torch as t,sys
from torch import nn
ck=t.load('runs/v1/gru.pt',map_location='cpu')
g=nn.GRU(1,16,batch_first=True);out=nn.Linear(16,1)
for key,m in [('gru',g),('out',out)]:m.load_state_dict({k.split('.',1)[1]:v for k,v in ck['model'].items() if k.startswith(key+'.')})
x=t.tensor(list(map(float,sys.argv[1:]))).reshape(1,7,1)
with t.no_grad():print((out(g((x-ck['mu'])/ck['sd'])[0][:,-1])*ck['sd']+ck['mu']).item())
