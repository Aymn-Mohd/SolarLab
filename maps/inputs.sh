set -eu
test ! -e runs/usage-hold/PAUSED
.local/v8/bin/python -m v88.build "$1" data/v88/verified2/dubai-100-mature data/maps/agri_v2_site/agrisolar-100-*
.local/v8/bin/python -m maps.studio "$1"
