#!/bin/bash
cd "$(dirname "$(realpath "$0")")"
TZ=Asia/Dubai date
~/.local/bin/tmux ls
for job in power train validation paired images learn finish expand; do
  printf '%-12s ' "$job"; test ! -e "runs/v1/$job.exit" || cat "runs/v1/$job.exit"
  tail -1 "runs/v1/$job.log" 2>/dev/null |cut -c1-100
done
df -h .
