#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
: "${DISPLAY:?Run on the ZBOX desktop with an active display}"
mkdir -p .local
export DUST_PROFILE=synced
test -f data/v8dust/synced/movie.json
exec bash v8/kit.sh v8/dust/isaac.py --gui "$@"
