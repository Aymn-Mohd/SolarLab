set -eu
bash v85/gpu.sh "$1-contact" v8/contact.py "$1" --planar-lanes
.local/v8/bin/python v8/contact_report.py "$1"
python3 - "$1" <<'PY'
import sys,json
rows=json.load(open('data/v8/'+sys.argv[1]+'/summary.json'))
assert all(not any(r[k] for k in ['penetration','lift','stall']) for r in rows)
PY
