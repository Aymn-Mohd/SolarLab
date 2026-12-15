set -e
source twin/env.sh
export ROS_DOMAIN_ID=96
d=$PWD/.local/v6
export LD_LIBRARY_PATH=$d/minstall/lib:$d/fb:$LD_LIBRARY_PATH
sed -e 's/scan_rate: 10/scan_rate: 20/;s/scan_line: 32/scan_line: 12/;s/timestamp_unit: 2/timestamp_unit: 0/;s/0.28/0.45/;s/pcd_save_en: true/pcd_save_en: false/;s/point_filter_num: 4/point_filter_num: 1/;s/blind: 2.0/blind: 0.1/;s/: 0.5$/: 0.15/' "$d/fast/config/velodyne.yaml" >"$d/lio.yaml"
for seed in 100 101;do
 folder=data/v6/$1/$seed
 if test -f "$folder/score.json";then continue;fi
 "$d/fb/fastlio_mapping" --ros-args --params-file "$d/lio.yaml" & pid=$!
 trap 'kill -INT $pid 2>/dev/null || true' EXIT
 python3 -u v6/lio.py "$seed" "$folder"
 kill -INT "$pid";wait "$pid" || true;trap - EXIT
done
