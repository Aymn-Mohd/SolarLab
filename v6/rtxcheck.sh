set -e
export ROS_DOMAIN_ID=92
out=data/v6/camera-ms
bin/solarlab twin --seed 100 --hours .00125 --speed 60 --sensor-rate 20 --period 10 --render isaac --model twin.examples:Flow --chunk 40 --resume --out "$out"
bin/solarlab audit --data "$out"
bin/solarlab eval --data "$out" --model twin.examples:Flow
bin/solarlab replay "$out" --speed 4
python3 - <<'PY'
from pathlib import Path
import numpy as np,json
root=Path('data/v6/camera-ms')
pred=[json.loads(line) for f in sorted(root.glob('chunk-*/predictions.jsonl')) for line in f.read_text().splitlines()]
off=[json.loads(line) for line in max(Path('data/v6').glob('eval-*/predictions.jsonl'),key=lambda p:p.stat().st_mtime).read_text().splitlines()]
assert len(pred)==len(off)==91
assert all(a['output']==b['output'] and a['sim_ns']==b['sim_ns'] for a,b in zip(pred,off))
print('91 online/offline identical',np.percentile([a['latency_ms'] for a in pred],[50,95,100]))
PY
