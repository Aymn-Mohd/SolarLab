#!/bin/bash
set -eo pipefail
ulimit -c 0
for dir in "$@";do
 test ! -e runs/usage-hold/PAUSED
 test -f "$dir/done.json"
 .local/v8/bin/python -m v85.orb "$dir"
done
