from solar.loader import Dataset
import sys
import pandas as pd
data=Dataset(sys.argv[1]);errors=[]
for seed in data.splits.query("split=='validation'").seed:
    a=data.power(seed);t=data.power(seed,truth=True)
    a=a[(a.scenario=='ordinary')&(a.policy=='none')&(a.row>0)&a.eligible].copy()
    a['ratio']=a.p_meas_w/a.p_pred_w
    cols=['seed','scenario','layout_hash','policy','time','row']
    z=a.merge(t[cols+['sr_true']],on=cols,validate='one_to_one')
    e=z.groupby([z.time.dt.date,z.row])[['ratio','sr_true']].mean()
    errors.extend((e.ratio-e.sr_true).abs().tolist())
print(len(errors),'row days, measured reference MAE pp',100*sum(errors)/len(errors))
seq=data.sequences.iloc[0].sequence
assert 'sr_true' not in data.paired(seq)
assert data.crop(seq,0).shape==(224,224,3)
print(seq,data.frame(seq,8)['rgb'].shape,len(data.paired(seq,truth=True)))
