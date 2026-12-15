#!/bin/bash
# Optional local builds. Pin every external checkout, refuse unrelated local folders.
set -euo pipefail
root=$PWD
mkdir -p .local/v6
while read -r name sha;do
 case "$name" in
  orb) upstream=UZ-SLAMLab/ORB_SLAM3;;
  pangolin) upstream=stevenlovegrove/Pangolin;;
  fast) upstream=hku-mars/FAST_LIO;;
  livox) upstream=Livox-SDK/livox_ros_driver2;;
  MixVPR) upstream=amaralibey/MixVPR;;
  boq) upstream=amaralibey/Bag-of-Queries;;
  Hierarchical-Localization) upstream=cvg/Hierarchical-Localization;;
  *) exit 2;;
 esac
 dir=.local/v6/$name
 if ! test -d "$dir";then
  git init -q "$dir"
  git -C "$dir" remote add origin "https://github.com/$upstream.git"
  git -C "$dir" fetch --depth=1 origin "$sha"
  git -C "$dir" checkout --detach FETCH_HEAD
 fi
 test "$(git -C "$dir" rev-parse HEAD)" = "$sha"
done <v6/upstream.lock
git -C .local/v6/fast submodule update --init
d=$PWD/.local/v6
tar -xf "$d/orb/Vocabulary/ORBvoc.txt.tar.gz" -C "$d/orb/Vocabulary"
for k in boq mix netvlad;do test -f "$d/$k.weights" || bash v6/weights.sh "$k";done
(cd "$d";sha256sum -c "$root/v6/weights.sha256")
cmake -S "$d/pangolin" -B "$d/pb" -DCMAKE_INSTALL_PREFIX="$d/prefix" -DBUILD_EXAMPLES=OFF -DBUILD_TOOLS=OFF -DBUILD_PANGOLIN_PYTHON=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build "$d/pb" -j4
cmake --install "$d/pb"
for p in DBoW2 g2o;do
 cmake -S "$d/orb/Thirdparty/$p" -B "$d/orb/build-$p" -DCMAKE_CXX_STANDARD=14 -DCMAKE_BUILD_TYPE=Release
 cmake --build "$d/orb/build-$p" -j4
done
bash v6/build.sh
bash v6/compile.sh
bash v6/buildfast.sh
uv=$HOME/.local/bin/uv
test -d "$d/cuda" || "$uv" venv --python 3.12 "$d/cuda"
"$uv" pip install --python "$d/cuda/bin/python" -r v6/cuda.lock --extra-index-url https://download.pytorch.org/whl/cu124 --index-strategy unsafe-best-match
