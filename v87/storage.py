"""Lossless, non-pickle capture I/O. Both earlier NPY and compact masks are readable."""
from pathlib import Path
import zipfile
import numpy as np

def write_mask(base,mask,compact=False):
    from PIL import Image
    path=Path(base)
    if mask.ndim!=2 or mask.dtype.kind!='u' or mask.itemsize>4:raise ValueError('unsigned mask up to 32 bits required')
    if compact and mask.max(initial=0)<=65535:
        with Path(str(path)+'.png').open('xb') as f:
            Image.fromarray(mask.astype('<u2')).save(f,format='PNG',compress_level=1)
    else:
        with Path(str(path)+'.npy').open('xb') as f:np.save(f,mask,allow_pickle=False)

def read_mask(base):
    from PIL import Image
    files=[Path(str(base)+k) for k in ('.npy','.png') if Path(str(base)+k).exists()]
    if len(files)!=1:raise ValueError(f'missing or ambiguous mask {base}')
    p=files[0]
    if p.suffix=='.npy':return np.load(p,allow_pickle=False)
    with Image.open(p) as f:return np.array(f,dtype=np.uint32)

def save(fp,fast=False,**arrays):
    if not fast:return np.savez_compressed(fp,**arrays)
    with zipfile.ZipFile(fp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for key,value in arrays.items():
            with archive.open(key+'.npy','w',force_zip64=True) as member:
                np.lib.format.write_array(member,np.asanyarray(value),allow_pickle=False)
