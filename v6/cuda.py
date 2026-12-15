from twin.examples import Torch,Onnx
import cv2,json,numpy as np,torch,onnxruntime as ort
from pathlib import Path
assert torch.cuda.is_available()
ort.preload_dlls()
obs=dict(rgb=cv2.imread('data/v6/vpr/100-5-1/0000.png')[:,:,::-1])
o={}
for cls,suffix in [(Torch,'pt'),(Onnx,'onnx')]:
 vals=[]
 for device in ['cpu','cuda']:
  m=cls();m.load(dict(weights='runs/v5/mean.'+suffix,device=device))
  vals.append(m.predict(obs)['value'])
  print(cls.__name__,device,vals[-1],flush=True)
 assert abs(vals[1]-vals[0])<1e-4
 o[cls.__name__]=vals
Path('data/v6/cuda.json').write_text(json.dumps(o))
