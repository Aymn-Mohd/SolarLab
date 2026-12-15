import numpy as np
from v8.energy.electrical import unique_rows
rng = np.random.default_rng(100)
for t in range(3000):
    n = 12
    base = rng.uniform(0, 1100, (rng.integers(1, 5), 12, 6))
    maps = base[rng.integers(0, len(base), n)].copy()
    if t % 3 == 0:
        maps[rng.integers(0, n)] *= rng.choice([1.0, 0.25, 0.0])
    if t % 7 == 0:
        maps[:] = maps[0]
    r = np.round(maps, 2).reshape(n, -1)
    u0, i0, c0 = np.unique(r, axis=0, return_inverse=True, return_counts=True)
    u1, i1, c1 = unique_rows(maps)
    assert np.array_equal(u0, u1) and np.array_equal(np.ravel(i0), i1) and np.array_equal(c0, c1), t
print('unique_rows matches np.unique on 3000 cases')
