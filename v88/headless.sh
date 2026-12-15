set -eu
for p in dubai tracker europe agrisolar;do
 test ! -e runs/usage-hold/PAUSED
 echo "Checking $p"
 bash studio/isaac-park.sh "$p" --check
done
