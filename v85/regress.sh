#!/bin/bash
set -eo pipefail
guard(){ test ! -e runs/usage-hold/PAUSED; }
guard
export CUDA_VISIBLE_DEVICES= ROS_DOMAIN_ID=106 PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers
d=$(mktemp -d data/v85/regression.XXXXXX)
echo "$d"
.local/v8/bin/python -m unittest discover -s v8/farm/tests
guard
npm --prefix studio test
guard
.local/viewqa/bin/python -u v8/dust/qa.py
guard
sed "s@q=data/v7/kimber/qa@q=$d/qa@" v7/kimber_regress.sh | bash
guard
sha256sum .local/v6/{netvlad,boq,mix}.weights .local/v6/orb/{track,Vocabulary/ORBvoc.txt} .local/v6/fb/fastlio_mapping > runs/v85/external.sha256
for m in mix boq netvlad;do
 guard
 .local/v6/cuda/bin/python v6/vpr.py "$m" smoke
done
echo REGRESSION_PASS
