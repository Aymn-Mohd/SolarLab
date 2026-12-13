#!/bin/bash
set -eu
if [ "$2" != worker ]; then cd "$(dirname "$(realpath "$0")")"; fi
export PATH="$HOME/.local/bin:$PATH" PYTHONPATH="$PWD" TZ=Asia/Dubai
name=$1
log=$PWD/runs/v1/$name
if [ "$2" = worker ]; then
 shift 2
 exec >>"$log.log" 2>&1
 trap 'echo $? > "$log.exit.tmp"; mv "$log.exit.tmp" "$log.exit"; date' EXIT
 date; echo "$@"
 "$@"
else
 shift
 if tmux has-session -t "=solar-$name" 2>/dev/null; then echo "Already running solar-$name"; exit 0; fi
 if test -e "$log.exit"; then mv "$log.exit" "$log.exit.$(date +%s)"; fi
 printf -v args '%q ' "$@"
 cp "$PWD/job.sh" "$PWD/.local/job-$name.sh"
 tmux new-session -d -s solar-$name "cd $PWD && bash $PWD/.local/job-$name.sh $name worker $args"
 tmux ls
fi
