#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
test ! -e runs/usage-hold/PAUSED || exit 75
bash maps/inputs.sh "$1"
node maps/web.mjs "$1"
PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers .local/viewqa/bin/python maps/check_web.py "$1"
