"""Image-only retrieval, labels joined only after descriptor search."""
import torch,sys,cv2,numpy as np,json,time,os
from pathlib import Path
from twin.metrics import retrieval
from twin.examples import Nearest
from torch.nn import functional as F
base=Path('.local/v6').resolve()
root=Path('data/v6/vpr')
torch.set_num_threads(3)
def model(name):
 if name=='netvlad':
  sys.path.insert(0,str(base/'Hierarchical-Localization'))
  from hloc.extractors.netvlad import NetVLAD
  torch.hub.set_dir(str(base/'hub'))
  w=base/'hub/netvlad/VGG16-NetVLAD-Pitts30K.mat'
  w.parent.mkdir(exist_ok=True,parents=True)
  assert (base/'netvlad.weights').exists()
  if not w.exists():w.symlink_to(base/'netvlad.weights')
  return NetVLAD({}).eval()
 if name=='boq':
  sys.path.insert(0,str(base/'boq'))
  from hubconf import ResNet,BoQ,VPRModel
  m=VPRModel(ResNet(backbone_name='resnet50',crop_last_block=True,pretrained=False),BoQ(in_channels=1024,proj_channels=512,num_queries=64,num_layers=2,row_dim=32))
 else:
  sys.path.insert(0,str(base/'MixVPR'))
  sys.path[:0]=[str(base/'MixVPR/models/backbones'),str(base/'MixVPR/models/aggregators')]
  from resnet import ResNet
  from mixvpr import MixVPR
  m=torch.nn.Module()
  m.backbone=ResNet(pretrained=False,layers_to_crop=[4])
  m.aggregator=MixVPR(in_channels=1024,in_h=20,in_w=20,out_channels=1024,mix_depth=4,mlp_ratio=1,out_rows=4)
 m.load_state_dict(torch.load(base/(name+'.weights'),weights_only=True,map_location='cpu'),strict=True)
 return m.eval()

@torch.inference_mode()
def encode(m,name,images,device,shared=False):
 batch=np.stack(images)
 x=(torch.from_numpy(batch).to(device) if shared else torch.tensor(batch,device=device)).permute(0,3,1,2).float()/255
 if name=='netvlad':return m({'image':x})['global_descriptor'].cpu()
 size=384 if name=='boq' else 320
 x=F.interpolate(x,(size,size),mode='bicubic' if name=='boq' else 'bilinear',align_corners=False,antialias=True)
 x=(x-x.new_tensor([.485,.456,.406])[None,:,None,None])/x.new_tensor([.229,.224,.225])[None,:,None,None]
 return (m(x)[0] if name=='boq' else m.aggregator(m.backbone(x))).cpu()

def read(d,i):return cv2.imread(str(d/f'{i:04}.png'))[:,:,::-1].copy()
def evaluate(name,device):
 m=None if name=='thumb' else model(name)
 if m:
  sample=[read(root/'100-5-0',0)]
  a=encode(m,name,sample,'cpu')
  print(name,a.shape,torch.isfinite(a).all().item(),flush=True)
  if device=='smoke':return
  m.to(device)
  diff=float((a-encode(m,name,sample,device)).abs().max())
  print('cpu-device error',diff,flush=True)
 rows=[]
 for d in sorted(root.glob('10[01]-*-?')):
  target=d/(name+'.json')
  if not target.exists():
   start=time.monotonic()
   assert json.loads((d/'render.json').read_text())['count']==280
   if m:
    f=torch.cat([encode(m,name,[read(d,i) for i in range(j,j+4)],device) for j in range(0,280,4)])
    assert torch.isfinite(f).all()
    f=F.normalize(f)
    ids=(f[140:]@f[:140].T).argmax(dim=1).tolist()
   else:
    n=Nearest();n.reset()
    ids=[n.predict(dict(rgb=read(d,i),database=i<140))['index'] for i in range(280)][140:]
   s=json.loads((d/'snapshot.json').read_text())
   pos=[[x,y,k] for x,y,_,k,_ in s['poses']]
   row=dict(model=name,**s['case'],**retrieval(pos[:140],list(zip(pos[140:],ids)),5),matches=ids,wall=time.monotonic()-start,device=device if m else 'cpu',cpu_delta=diff if m else None)
   tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(row));tmp.replace(target)
  rows.append(json.loads(target.read_text()))
  print(d,name,rows[-1]['wrr'],flush=True)
 assert len(rows)==20
 (root/(name+'.json')).write_text(json.dumps(rows))
if __name__=='__main__':evaluate(*sys.argv[1:])
