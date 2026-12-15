"""Development sanity gates for new calls to the original runner."""
from pathlib import Path
import numpy as np
def drift(gt,est):
    def path(x):
        return float(np.linalg.norm(np.diff(np.asarray(x)[:,1:4],axis=0),axis=1).sum()) if len(x)>1 else 0.
    ref=path(gt);found=path(est)
    return dict(path_m=found,gt_path_m=ref,tracked=len(est)/len(gt) if gt else 0.,motion_valid=bool(len(est)>=.9*len(gt) and ref>0 and .5<=found/ref<=1.5))
