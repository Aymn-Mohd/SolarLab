set -eu
export PYTHONPATH="$PWD"
.cpu/bin/python tools/lighting.py
.cpu/bin/python tools/catalog.py
.cpu/bin/python tools/metadata.py
.cpu/bin/python tools/report.py
node tools/check_replay.js
bash package.sh
