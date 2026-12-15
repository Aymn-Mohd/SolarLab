set -e
mkdir -p .local/gz-{debs,root}
cd .local/gz-debs
apt-get -s --no-install-recommends install gazebo libgazebo-dev ros-humble-gazebo-ros-pkgs | awk '/^Inst /{print $2}' |grep -vE 'dev$' > ../../runs/v5/gz-deps
echo libgazebo-dev >>../../runs/v5/gz-deps
xargs -a ../../runs/v5/gz-deps -P4 -n4 apt-get -o Acquire::Retries=1 download || true
for p in *.deb;do dpkg-deb -x "$p" ../gz-root;done
sha256sum *.deb >../../runs/v5/gazebo.sha256
