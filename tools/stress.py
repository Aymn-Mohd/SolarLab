"""Frozen robustness probe. Shift only nonreference meter gain by +2%."""
from pathlib import Path
import torch as t,pandas as pd,numpy as np,json
from torch import nn
R=Path('runs/v1');D=Path('data/v1')
ck=t.load(R/'gru.pt');g=nn.GRU(1,16,batch_first=True);head=nn.Linear(16,1)
for key,module in [('gru',g),('out',head)]:module.load_state_dict({k.split('.',1)[1]:v for k,v in ck['model'].items() if k.startswith(key+'.')})
width=json.loads((R/'validation.json').read_text())['ordinary']['total']
a=pd.read_parquet(D/'validation-ordinary-predictions.parquet')
x=t.tensor(a[[f'x{i}' for i in range(7)]].values,dtype=t.float32)[:,:,None]*1.02
with t.no_grad():a['gru']=(head(g((x-ck['mu'])/ck['sd'])[0][:,-1])*ck['sd']+ck['mu']).flatten().numpy()
a['ratio']*=1.02;a['legacy600']*=1.02
def scores(z):
    report={}
    for model in width:
        e=100*(z[model]-z.sr_true);w=width[model]['width_pp']
        report[model]=dict(n=len(z),mae=e.abs().mean(),rmse=np.sqrt((e*e).mean()),bias=e.mean(),width_pp=w,coverage=(abs(e)<=w/2).mean())
    return report
result=dict(total=scores(a),seeds={str(k):scores(v) for k,v in a.groupby('seed')})
print(result['total']);(R/'gain-stress.json').write_text(json.dumps(result,indent=2))
