#!/bin/bash
set -eo pipefail
test ! -e runs/usage-hold/PAUSED
d=releases/v0.8.5-dev
export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
.local/viewqa/bin/python v85/view_check.py
git rev-parse HEAD >runs/v85/SOURCE_COMMIT
git archive --format=tar --add-file=runs/v85/SOURCE_COMMIT HEAD README.md docs notes/decisions.md bin/solarlab twin studio solar sim.py configs/farm.yaml v3/farm.yaml tools/render.py tools/dubai_scene.py assets/README.md requirements.txt v3/launch v6 v7 v8 v85 | gzip >"$d/source.tar.gz"
tar -czf "$d/sample.tar.gz" data/v6/paired/live/snapshot.json data/v8/{reference/layout.json,stream-100-5-flat,stream-100-5-rolling,stream-101-5-flat/farm.usda,stream-101-5-flat/plant.json,physical,first-ros,physical-ros,contact3,pv,ir,pose} data/v85/{drive-*/trace.json,*-drive-*/{history,complete,catalogue,plant}.json,*-drive-*/*.tum,stream-drive-rolling-ros,ir/*.png,tiles/stream-100-5-flat/{full,stream}/0000.npz} data/v8dust/synced/settled.json
test ! -e runs/usage-hold/PAUSED
bash v85/install.sh
