set -eu
while [ ! -e runs/v1/paired.exit ] && [ ! -f data/v1/100/dry/night-46-12/render.json ]; do sleep 2; done
while ! flock -n .local/gpu.lock true; do sleep 2; done
.cpu/bin/python -c "import json;assert all(v['ok'] for k,v in json.load(open('runs/v1/visual.json')).items() if k!='brightness')"
sha256sum -c runs/v1/images.freeze
.cpu/bin/python tools/batch.py train
