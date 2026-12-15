set -eo pipefail
npm --prefix studio test
npm --prefix studio run build
bash twin/live.sh
(export PLAYWRIGHT_BROWSERS_PATH=$PWD/.local/browsers; cd studio; ../.local/viewqa/bin/python -u ../v7/studio_test.py)
sed "s@q=data/v7/kimber/qa@q=data/v7/integration-$(date +%s)@" v7/kimber_regress.sh | bash
