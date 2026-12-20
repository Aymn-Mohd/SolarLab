set -eu
# The private libraries were extracted for one specific kernel/user-space mismatch.
# Keep the native runtime on repaired hosts, even if the old cache still exists.
if [[ $(cat /sys/module/nvidia/version 2>/dev/null || true) != 580.178.04 ]] ||
   [[ $(readlink -f /usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1) != *.580.196.07 ]]; then
  exec "$@"
fi
export LD_LIBRARY_PATH="$PWD/.local/match${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
args=(--dev-bind / / --unshare-user --die-with-parent)
for dst in /usr/lib/x86_64-linux-gnu/*580.196.07; do
 src=$PWD/.local/nv/$(basename "${dst%580.196.07}")580.178.04
 if test -f "$src"; then args+=(--ro-bind "$src" "$dst"); fi
done
exec bwrap "${args[@]}" "$@"
