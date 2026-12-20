# Same ORB-SLAM3 tracker as build_orb.sh, plus the active Atlas map id as a 10th column (.local/v9/track).
set -e
mkdir -p .local/v9
d=$PWD/.local/v6/orb
flags=$(sed -n 's/^CXX_INCLUDES = //p' "$d/b6/CMakeFiles/ORB_SLAM3.dir/flags.make")
g++ -DSOLAR_FAST_ORB -DSOLAR_MAP_ID -rdynamic -DHAVE_GLEW -DHAVE_EIGEN -DCOMPILEDWITHC11 -std=c++14 -O2 -DNDEBUG -march=native $flags v6/orb.cc -L"$d/lib" -Wl,-rpath,"$d/lib" -lORB_SLAM3 -L"$d/Thirdparty/DBoW2/lib" -lDBoW2 "$PWD"/.local/v6/prefix/lib/libpango*.so -lGL -lGLEW $(pkg-config --libs opencv4) -o .local/v9/track
