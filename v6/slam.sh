set -e
ulimit -c 0
export LD_LIBRARY_PATH="$PWD/.local/v6/prefix/lib:$LD_LIBRARY_PATH"
test -x .local/v6/orb/track || bash v6/compile.sh
python3 -c 'from v6.orb import run;assert run(("compact",100,0,"rgbd",0))["rc"]==0'
/usr/bin/time -v python3 -u v6/orb.py
