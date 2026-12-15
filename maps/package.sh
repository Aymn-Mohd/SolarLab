set -euo pipefail
test ! -e runs/usage-hold/PAUSED
r=runs/maps/rc
d=$1
mkdir "$d"
cp "$r"/web2/SolarLab-Studio.html maps/CREDITS.md "$d"
mkdir "$d"/{evidence,source,preview}
cp "$r"/web2/*.png "$d/preview"
cp -r "$r"/day1 "$d/hourly"
cp -r "$r"/sample1 "$d/snapshots"
cp -r "$r"/obs5/ir "$d/thermal"
cp "$d"/hourly/europe/one-panel-per-row.csv "$d/Europe-24-example-panels.csv"
cp "$d"/snapshots/europe-mature/dust-panels.csv "$d/Europe-all-panels.csv"
cp "$d"/snapshots/europe-mature/dust-rows.csv "$d/Europe-24-rows.csv"
tar czf "$d/sensors-and-ros.tar.gz" -C "$r/obs5" sensors ros
cp /tmp/solar_rviz_3d/view.mp4 "$d/preview/europe-rviz-previous.mp4"
for job in web2 observe5 day1 validate1 samples1 regress1 sensors1 sensors2;do
 cp runs/v3/maps-$job.{log,exit} "$d/evidence"
done
tar czf "$d/source/map-inputs.tar.gz" data/maps/rc1
