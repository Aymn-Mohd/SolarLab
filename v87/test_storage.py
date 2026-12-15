import numpy as np,sys,time,tempfile,io
from pathlib import Path
from v87.storage import read_mask,write_mask,save
d=Path(tempfile.mkdtemp(dir='data/v87/c'))
if sys.argv[1]=='mask':
 files=sorted(Path('data/v85/turn-100-plain/nav/instance').glob('*.npy'));assert len(files)==641
 sizes=[0,0];t=[0,0];count=0
 for f in files:
  a=read_mask(f.parent/f.stem);sizes[0]+=f.stat().st_size
  for i in [0,1]:
   p=d/(str(i)+'-'+f.stem)
   tic=time.perf_counter();write_mask(p,a,bool(i));t[i]+=time.perf_counter()-tic
   assert np.array_equal(a,read_mask(p))
 for a in [65535,65536,2**32-1]:
  p=d/str(a);write_mask(p,np.array([[a]],'u4'),True)
  assert read_mask(p)[0,0]==a
 print(len(files),sizes[0],sum(x.stat().st_size for x in d.glob('1-*')),len(list(d.glob('1-*.png'))),t)
else:
 files=sorted(Path('data/v8/stream-100-5-flat').glob('*.npz'));assert len(files)==120
 sizes=[0,0];t=[0,0]
 for f in files:
  with np.load(f) as data:arrays=dict(data)
  for i in (0,1):
   buf=io.BytesIO();start=time.perf_counter();save(buf,bool(i),**arrays);t[i]+=time.perf_counter()-start;sizes[i]+=buf.tell()
   buf.seek(0)
   with np.load(buf) as a:assert all(np.array_equal(v,a[k]) for k,v in arrays.items())
 print(len(files),sizes,t)
