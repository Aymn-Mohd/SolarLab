set -e
cd .local/v6
case $1 in
netvlad) u=https://cvg-data.inf.ethz.ch/hloc/netvlad/Pitts30K_struct.mat;;
boq) u=https://github.com/amaralibey/Bag-of-Queries/releases/download/v1.0/resnet50_16384.pth;;
mix) u='https://drive.usercontent.google.com/download?id=1vuz3PvnR7vxnDDLQrdHJaOA04SQrtk5L&export=download&confirm=t';;
esac
curl -fsSL --retry 2 --max-time 900 -C - "$u" -o "$1.partial"
test $(stat -c%s "$1.partial") -gt 10000000
mv "$1.partial" "$1.weights"; sha256sum "$1.weights"
