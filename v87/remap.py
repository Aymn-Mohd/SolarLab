import numpy as np
def remap(mask,lut,labels):
    # Bound the fast table even when the renderer uses UINT_MAX for background.
    dense=np.full(65536,-1,np.int32)
    dense[0]=0
    extra={4294967295:0}
    for raw,name in lut.items():
        key=int(raw)
        obj=str(name).split('/')[-1]
        if obj not in labels:continue
        if 0<=key<len(dense):dense[key]=labels[obj]
        else:extra[key]=labels[obj]
    high=mask>=len(dense)
    out=dense[mask.astype(np.uint16)]
    if high.any():
        for key in np.unique(mask[high]):
            if int(key) not in extra:raise ValueError(f'unknown wide ID {key}')
            out[mask==key]=extra[int(key)]
    if (out<0).any() or out.max()>65535:raise ValueError('unresolved instance')
    return out.astype('u2'),lut
