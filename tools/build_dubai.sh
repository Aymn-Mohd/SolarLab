#!/bin/bash
# After the Isaac job exits successfully, rebuild both offline viewers and audit.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
export PYTHONPATH=$PWD
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.cpu/bin/python tools/replay.py
.cpu/bin/python tools/replay.py --external-frames
.cpu/bin/python tools/dubai_audit.py
.local/viewqa/bin/python tools/check_dubai.py
cd releases/dubai
sha256sum SolarLab.html *.png *.json *.csv *.md external/{SolarLab.html,frames/*} > SHA256SUMS
sha256sum -c --quiet SHA256SUMS
