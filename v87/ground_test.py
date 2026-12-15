import numpy as np
from v8.sensors import Sensors
from v8.farm import Farm
for terrain in ('flat','rolling'):
 f=Farm(dict(seed=100,terrain=terrain,rows=100,columns=12))
 s=Sensors(f,100)
 pts=np.array([[1.,19.3],[5.,281.3],[7.,590.],[26.,5.],[-10.2,-7.]])
 z=s.ground(pts)
 assert np.array_equal(z,np.broadcast_to(f.height(*pts.T),z.shape))
 print(terrain,z)
