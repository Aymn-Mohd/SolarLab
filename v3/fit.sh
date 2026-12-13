set -e
.cpu/bin/python -m solar.est build
.train/bin/python v3/train.py
.cpu/bin/python -c "from solar.est import *;z=np.load('runs/v3/parity.npz'); np.testing.assert_allclose(Ensemble().predict(z['x'])[0],z['expected'],atol=1e-6)"
.cpu/bin/python -m solar.est cal
