#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
hostname
whoami
pwd
TZ=Asia/Dubai date
uname -sm
df -h .
for cmd in node npm npx tmux git python3.12 python3 nvidia-smi; do
  command -v "$cmd" || echo "Missing on PATH: $cmd"
done
if command -v node >/dev/null; then node -v; fi
if command -v npm >/dev/null; then npm -v; fi
if command -v nvidia-smi >/dev/null; then nvidia-smi || echo 'GPU query failed'; fi
for launcher in "$HOME"/isaacsim/python.sh "$HOME"/.local/share/ov/pkg/isaac-sim-*/python.sh; do
  if test -x "$launcher"; then printf 'Isaac launcher %s\n' "$launcher"; fi
done
sha256sum -c results/MANIFEST.txt --quiet
echo 'Bundled dataset checksums passed. Review tool availability above.'
