"""Direct Sandia in Inverter.ac vs pvlib.inverter.sandia_multi on random and edge inputs (exact)."""
import numpy as np
import pvlib
from v8.energy.electrical import Inverter, _sandia_unclipped
inv = Inverter()
q = inv.params
rng = np.random.default_rng(101)
cases = [([1.0, 1.0], [0.0, 1e-9]), ([400.0, 380.0], [q['Pso'] * 0.4, q['Pso'] * 0.5]), ([700.0, 690.0], [9000.0, 8000.0])]
for _ in range(200000):
    cases.append((list(rng.uniform(1, 600, 2)), list(rng.uniform(0, 1, 2) * rng.choice([20, 200, 2000, 9000, 15000]))))
bad = 0
for v, p in cases:
    v2 = [max(float(x), 1.0) for x in v]; p2 = [max(float(x), 0.0) for x in p]
    if sum(p2) <= 0:
        continue
    ref = float(pvlib.inverter.sandia_multi(tuple(v2), tuple(p2), q))
    want = (max(ref, 0.0), max(_sandia_unclipped(v2, p2, q), ref, 0.0))
    got = inv.ac(v, p)
    bad += got != want
print('sandia direct mismatches', bad, 'of', len(cases))
raise SystemExit(1 if bad else 0)
