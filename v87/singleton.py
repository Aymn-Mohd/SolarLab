import numpy as np
from v8.energy.electrical import local_mpp
assert local_mpp(np.array([1.,2.,3.]),np.array([30.,20.,10.]),18.,(19.,21.))==dict(p=40.,i=2.,v=20.,k=1,in_window=True)
