set -e
d=$PWD/.local/v6
sed -i "s/c++11/c++14/g" "$d/orb/CMakeLists.txt"
cmake -S "$d/orb" -B "$d/orb/b6" -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$d/prefix"
cmake --build "$d/orb/b6" --target ORB_SLAM3 -j3
