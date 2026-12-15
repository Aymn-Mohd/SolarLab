#!/bin/bash
set -eo pipefail
cd "$(dirname "$(realpath "$0")")/.."
root=$PWD
mkdir -p .local/{humble-debs,overlay} runs/v5
cd .local/humble-debs
apt-get -s --no-install-recommends install ros-humble-rosbag2-storage-mcap ros-humble-diagnostic-updater ros-humble-robot-localization ros-humble-navigation2 ros-humble-nav2-bringup | awk '/^Inst /{print $2}' | grep -E '^ros-|^lib(geographic19|omp5|ceres2|.*magick.*-12|.*magick.*-3|amd2|cholmod3|gflags2|google-glog0|metis5|spqr2|cxsparse3|camd2|ccolamd2|colamd2)' > "$root/runs/v5/needs"
cat "$root/runs/v5/needs" | xargs -n 4 -P 5 apt-get -o Acquire::Retries=2 download || echo 'Partial download, inspect log'
for f in *.deb; do dpkg-deb -x "$f" ../overlay; done
sha256sum *.deb > "$root/runs/v5/overlay.sha256"
cd "$root"
dpkg-query -W 'ros-humble-*' > runs/v5/humble.lock
