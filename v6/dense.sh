set -e
ulimit -c 0
export LD_LIBRARY_PATH=$PWD/.local/v6/prefix/lib:$LD_LIBRARY_PATH
d=$PWD/data/v6/dense
mkdir -p "$d/rgb" "$d/depth"
cat data/v6/camera/chunk-*/rgb.txt > "$d/rgb.txt"
cat data/v6/camera/chunk-*/groundtruth.txt > "$d/groundtruth.txt"
for kind in rgb depth;do ln -sf "$PWD"/data/v6/camera/chunk-*/$kind/*.png "$d/$kind/";done
sed 's/Camera.fps: 1$/Camera.fps: 20/' data/v6/orb/compact.yaml > "$d/camera.yaml"
for mode in mono rgbd;do
 for rep in 1 2 3 4 5;do
  .local/v6/orb/track .local/v6/orb/Vocabulary/ORBvoc.txt "$d/camera.yaml" "$mode" "$d" "$d/$mode-$rep.txt" >"$d/$mode-$rep.log" 2>&1
  awk '$2==2{n++}END{print FILENAME,n+0,NR}' "$d/$mode-$rep.txt"
 done
done
