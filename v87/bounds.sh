set -eu
bin=$(mktemp "$PWD/runs/v87/bounds.XXXXXX")
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -no-pie v87/bounds.cpp -o "$bin"
"$bin"
echo '30 boundary cases passed'
