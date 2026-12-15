#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
p=${1:-dubai}
case "$p" in dubai|tracker|europe|agrisolar) ;; *) exit 2;; esac
args=()
if [[ ${2:-} == --check ]]; then args+=(--check)
elif [[ -z ${DISPLAY:-} ]]; then echo 'Launch from the ZBOX graphical desktop.';exit 2;fi
root=${SOLAR_PARK_ROOT:-data/v88/verified2}/$p-100-mature
sha256sum -c "$root/ready.sha256"
exec bash v88/gpu.sh "gui-$p-$(date +%s)-$$" "$root" "${args[@]}"
