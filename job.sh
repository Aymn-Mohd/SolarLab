#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")"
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
 printf -v args '%q ' "$@"
 tmux new-session -d -s solar-$name "cd $PWD && bash $PWD/job.sh $name worker $args"
 tmux ls
fi
