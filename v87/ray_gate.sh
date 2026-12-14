set -e
export SPIN_SO=$(mktemp "$PWD/runs/v87/scan-XXXXXX.so")
g++ -std=c++17 -O3 -march=native -ffp-contract=off -fPIC -shared v85/ray.cpp -o "$SPIN_SO"
bash v87/spin_gate.sh
