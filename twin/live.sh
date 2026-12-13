set -eu
cd "$(dirname "$(realpath "$0")")/../studio"
tmp=$(mktemp -d)
trap 'rm -f "$tmp/app.js" "$tmp/build.mjs"' EXIT
cat app.js ../twin/link.js >dist/live-entry.js
sed -i "s|from './|from '../|g" dist/live-entry.js
sed "s|'app.js'|'dist/live-entry.js'|;s/SolarLab-Studio.html/Twin.html/" build.js >dist/live-build.mjs
node dist/live-build.mjs
