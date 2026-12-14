#!/bin/bash
set -eo pipefail
guard(){ test ! -e runs/usage-hold/PAUSED; }
guard
.cpu/bin/python -m pytest v8/energy/tests -q -p no:cacheprovider
for s in 100 101;do
 guard
 .cpu/bin/python -m v8.energy paired data/v8energy/weather/dubai_sarah3_2023.csv --seed "$s" --out "data/v85/review-$s.json"
done
guard
.cpu/bin/python - <<'PY'
import json
from v8.energy.study import decide
for key in ['truth_ratio','case','future','sr','dust']:
 try:decide('fusion',power_ratio=.81,ochre_fraction=.1,**{key:.1})
 except ValueError:pass
 else:raise AssertionError(key)
for s in [100,101]:
 p=json.load(open(f'data/v85/review-{s}.json'))
 q=json.load(open(f'data/v8energy/results/paired-2023-seed{s}.json'))
 for k in ['cases','policies']:assert p[k]==q[k],k
print('POLICY_REVIEW_PASS')
PY
guard
.cpu/bin/python -m v85.energy
