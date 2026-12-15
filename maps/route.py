"""Move tight bends away from the padded exclusion mask. Keep the original lane order."""
import numpy as np
from scipy import ndimage as nd
from .farm import OCC

def repair(route,lo,free):
    p=route.copy()
    signed=(nd.distance_transform_edt(free)-nd.distance_transform_edt(~free))*OCC
    gy,gx=np.gradient(nd.gaussian_filter(signed,1.35),OCC)
    for _ in range(18):
        at=((p-lo)/OCC-.5).T[::-1]
        sample=lambda a:nd.map_coordinates(a,at,order=1)
        shift=np.stack([sample(gx),sample(gy)],1)*np.clip(.88-sample(signed),0,.18)[:,None]
        p+=nd.gaussian_filter1d(shift,1.6,axis=0)
    # Check the whole segment, including diagonal crossings between grid centres.
    for t in np.linspace(0,1,101):
        i=np.floor((p[:-1]*(1-t)+p[1:]*t-lo)/OCC).astype(int)
        assert free[i[:,1],i[:,0]].all()
    return p
