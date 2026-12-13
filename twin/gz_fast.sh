set -eo pipefail
mkdir -p .local/{gazebo,debcache}
for f in .local/gz-debs/*.deb;do case "$f" in *gazebo-common*|*libgazebo11*) continue;;esac; dpkg-deb -x "$f" .local/gazebo;done
cd .local/debcache
apt-get --print-uris download libgazebo11 gazebo-common | while read url f n sha;do
 url=$(echo "$url" |tr -d "'" |sed 's|http://ae.archive|https://archive|;s/%2b/+/g')
 curl -fsSL --retry 2 "$url" -o "$f"; echo "${sha#SHA512:}  $f"|sha512sum -c -
 dpkg-deb -x "$f" ../gazebo
done
