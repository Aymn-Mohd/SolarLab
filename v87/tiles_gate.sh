set -eu
export SOLAR_TILE_DIR=$PWD/data/v87/c/$1
mkdir "$SOLAR_TILE_DIR"
d=$SOLAR_TILE_DIR/test
.local/v8/bin/python -c "from v85.tiles import *;pack(Path('data/v8/stream-100-5-flat'),Path('$d'),True)"
for mode in full repeat stream;do
 test ! -e runs/usage-hold/PAUSED
 bash v85/gpu.sh "$1-$mode" v85/stream.py test "$mode" --fast-npz --fast-stream
done
.local/v8/bin/python -c "from v85.compare import *;assert compare(Path('$d'))"
