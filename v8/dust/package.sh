#!/bin/bash
set -euo pipefail
test ! -e runs/usage-hold/PAUSED
d=releases/v0.8-dust-dev
cp v8/dust/README.md data/v8dust/{studio.png,tests.json,checks.json,rocks-*.json,synced/summary.json,kit3/{capture.json,clean.png,airborne.png,settled.png,washed.png,rocks.png,sand.png}} "$d/"
tar --exclude=__pycache__ --exclude='*.pyc' -czf "$d/dust-demo.tar.gz" v8/dust v8/kit.sh v8/farm studio/{isaac-dust.sh,engine.js,surface.js,kimber.js,package.json,package-lock.json} assets/{diffuse.exr,README.md} docs/licences.md data/v8/stream-100-5-flat/{farm.usda,catalogue.json,plant.json} data/v8dust/{site.json,rocks-*.json,synced,kit3/{*.png,capture.json}}
root=$(mktemp -d "$PWD/data/v8dust/install.XXXXXXXX")
echo "$root"
tar -xzf "$d/dust-demo.tar.gz" -C "$root"
(
 cd "$root"
 unset PYTHONPATH
 npm --prefix studio ci --offline
 python3 -m v8.dust.rocks
 node v8/dust/test.mjs
 node v8/dust/export.mjs repeat
 for x in summary checkpoint movie;do cmp data/v8dust/{synced,repeat}/"$x.json";done
 node v8/dust/build.mjs kit3
 cmp releases/v0.8-dust-dev/SolarLab-Dust-Studio.html "$OLDPWD/$d/SolarLab-Dust-Studio.html"
)
(cd "$d";find . -type f ! -name SHA256SUMS -print0|sort -z|xargs -0 sha256sum >SHA256SUMS;sha256sum -c --quiet SHA256SUMS)
echo INSTALL_PASS
