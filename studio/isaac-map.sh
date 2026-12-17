#!/bin/bash
# isaac-map.sh [map] [--live-weather] [--live-hour H] [--check | --out NEW_DIR]   (no map: use `map` from configs/maps.yaml)
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
name=
if [[ $# -gt 0 && $1 != --* ]]; then name=$1;shift;fi
if [[ " $* " != *" --check "* && " $* " != *" --out "* && -z ${DISPLAY:-} ]]; then echo 'Launch from the ZBOX graphical desktop (or pass --check / --out NEW_DIR).';exit 2;fi
read -r name out sites < <(.local/v8/bin/python - "$name" <<'PY'
import sys,yaml
c=yaml.safe_load(open('configs/maps.yaml'));m=sys.argv[1] or c['map']
if m not in c['maps']:sys.exit(f"Unknown map '{m}'. Choose: {', '.join(c['maps'])}")
print(m,c['out'],*(v['site'] for v in c['maps'].values()))
PY
)
for s in $sites;do sha256sum --quiet -c "$s/ready.sha256";done
exec bash v88/gpu.sh "map-$name-$(date +%s)-$$" "$out/SolarLab-Maps.usda" --map "$name" "$@"
