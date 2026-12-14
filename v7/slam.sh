set -e
ulimit -c 0
echo 'Watching for complete dense captures'
exec .cpu/bin/python -u v7/orb.py
