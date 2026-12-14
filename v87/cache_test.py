import numpy as np
from v8.energy.electrical import StringModel,cec_module
a,b=[StringModel(cec_module()) for _ in range(2)]
first=a.cell_v([800],35.004)
second=b.cell_v([800],34.996)
print('max cell delta V',abs(first-second).max())
assert np.array_equal(first,second)
