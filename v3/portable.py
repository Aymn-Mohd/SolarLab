from image_net import *
from predict import infer
ck=t.load(R/'grid.pt',map_location='cpu')
assert ck['epoch']==10
model.load_state_dict(ck['net']);model.eval()
weights={k:v.detach().numpy() for k,v in ck['net'].items()}
errors=[]
for seed in [200,300,301]:
    for hour in [9,12,15]:
        files=sorted((D/str(seed)/'dry'/f'none-45-{hour}'/'crops').glob('*.png'))[::20]
        with t.no_grad():y=model(t.from_numpy(np.stack([tensor(f) for f in files]))).numpy()
        errors.extend(abs(y-infer(files,weights)))
assert len(errors)>100 and max(errors)<1e-5
np.savez(R/'grid-portable.npz',**weights)
record=dict(n=len(errors),max_abs_error=float(max(errors)),fit_crops=ck['n'])
print(record);(R/'portable.json').write_text(json.dumps(record))
