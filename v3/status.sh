#!/bin/bash
cd "$(dirname "$(realpath "$0")")/.."
TZ=Asia/Dubai date; df -h .
~/.local/bin/tmux ls
for job in v1/expand v3/extend v3/grid v3/finalize; do
 echo "$job"
 test ! -f runs/$job.exit || cat runs/$job.exit
 tail -1 runs/$job.log 2>/dev/null|cut -c1-155
done
cat runs/v3/extended_progress.json
