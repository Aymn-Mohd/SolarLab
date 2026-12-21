from fresh import *
import torch
from solarfusion.data import geometry
from solarfusion.model import CameraNet,predict_images,pool
sys.path.append(str(Path('tools').resolve()))
from crops import extract

def infer(day):
    links=json.loads((ROOT/f'links{day}.json').read_text())
    keys=sorted(set(x[-1] for x in links))
    frames=[]
    for k in keys:
        folder=RAW/k
        assert json.loads((folder/'render.json').read_text())['count']==5
        extract(folder)
        a=pd.read_parquet(folder/'crops.parquet')
        assert set(a.row)==set(range(1,6)) and (a.row==a.frame+1).all()
        frames.append(a.assign(scene=k))
    df=pd.concat(frames,ignore_index=True)
    print('inference',day,len(keys),len(df),flush=True)
    net=CameraNet('yolo',yolo_weights=str(MM/'weights/yolo26m_cls_dust.pt'))
    bank={k:{} for k in keys}
    for m in MODELS:
        state=torch.load(MM/'runs'/f'val-yolo-s{m}'/'weights.pt',map_location='cpu',weights_only=True)
        net.load_state_dict(state['vision'])
        subset=df[df.scene.isin({x[-1] for x in links if x[0]==m})].copy()
        imgs=np.stack([np.asarray(Image.open(f).convert('RGB')) for f in subset.file])
        mu,v=predict_images(net,imgs,geometry(subset),'cuda',batch=128)
        assert np.isfinite(mu).all() and np.all(v>0)
        subset['prediction']=1+mu/100
        subset['variance']=v/1e4
        for k,g in subset.groupby('scene'):
            bank[k][str(m)]=[pool(r.prediction.values,r.variance.values) for _,r in g.groupby('row')]
    atomic(ROOT/f'obs{day}.json',bank)
    print('scored',day,flush=True)

if __name__=='__main__':
    infer(int(sys.argv[1]))
