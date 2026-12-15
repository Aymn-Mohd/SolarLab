#!/bin/bash
set -eu
cd "$(dirname "$(realpath "$0")")/.."
tm=$HOME/.local/bin/tmux
need(){
    if "$tm" has-session -t "=$1" 2>/dev/null;then return 1;fi
    ! test -e "$2.exit" || ! grep -qx 0 "$2.exit"
}
sha256sum --quiet -c v3/freeze.sha256
if need solar-expand runs/v1/expand;then
    bash job.sh expand "$PWD/.cpu/bin/python" "$PWD/tools/expand.py"
fi
if need sl3-extend runs/v3/extend;then bash v3/launch extend "$PWD/.cpu/bin/python" "$PWD/v3/extend.py";fi
if need sl3-grid runs/v3/grid;then bash v3/launch grid bash "$PWD/v3/gridqueue.sh";fi
if need sl3-finalize runs/v3/finalize;then bash v3/launch finalize bash "$PWD/v3/finalize.sh";fi
bash v3/status.sh
