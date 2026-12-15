"""Experimental Isaac fast path. One dynamic atlas, bounded JPEG queue."""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from PIL import Image
import numpy as np,json,zlib

class Atlas:
 def __init__(self,folder,keys):
  import omni.ui as ui
  self.keys=keys
  self.folder=folder
  self.provider=ui.DynamicTextureProvider('SolarExperiment')
  self.index=json.loads((folder/'textures.json').read_text())
  self.clean=np.asarray(Image.open(folder/'clean.png').convert('RGBA'))
  self.pixels=np.tile(self.clean,(1,len(keys),1))
  self.last={}
  self.upload()
 def upload(self):
  self.provider.set_bytes_data(self.pixels.reshape(-1).tolist(),[self.pixels.shape[1],512])
 def apply(self,frame):
  changed=False
  for i,key in enumerate(self.keys):
   name=frame['textures'].get(key,'clean.png')
   if name==self.last.get(key):continue
   if name=='clean.png':a=self.clean
   else:
    pos,n=self.index[name]
    with (self.folder/'textures.bin').open('rb') as f:
     f.seek(pos);a=np.frombuffer(zlib.decompress(f.read(n)),np.uint8).reshape(512,256,4)
   self.pixels[:,256*i:256*(i+1)]=a
   self.last[key]=name;changed=True
  if changed:self.upload()
class Images:
 def __init__(self):
  self.pool=ThreadPoolExecutor(2);self.pending=deque()
 def write(self,array,path):
  if len(self.pending)>=4:self.pending.popleft().result()
  self.pending.append(self.pool.submit(Image.fromarray(array.copy()).save,path,quality=92))
 def close(self):
  self.pool.shutdown()
  for task in self.pending:task.result()
