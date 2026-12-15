set -e
source twin/env.sh
python3 - <<'PY'
from twin.bench import GEOMETRY,PITCH
import numpy as np
for s in [100,101]:
 for pitch in PITCH:
  for key in GEOMETRY:
   with np.load(f'data/v5/gazebo-sync/{s}-{pitch}-{key}.npz') as a:
    assert len(a)==len({x.tobytes() for x in a.values()})==40,(s,pitch,key)
print('1200 distinct within-condition Gazebo scans verified')
PY
for n in "$@";do
 /usr/bin/time -v bin/solarlab bench --exp e1b --seeds 100,101 --model twin.examples:Kiss --noise-seed "$n"
done
