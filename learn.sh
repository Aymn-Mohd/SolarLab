set -eu
while ! test -f runs/v1/images.exit; do sleep 5; done
test "$(cat runs/v1/images.exit)" = 0
.cpu/bin/python tools/visual.py
.cpu/bin/python tools/eval_loop.py --stage dev
.train/bin/python tools/cnn.py fit
.train/bin/python tools/cnn.py dev
sha256sum tools/*.py experiments/v1/* runs/v1/{config.yaml,splits.json,gru.pt,cnn.pt} > runs/v1/freeze.sha256
sha256sum -c runs/v1/freeze.sha256
.cpu/bin/python tools/batch.py validation
.cpu/bin/python tools/visual.py
.cpu/bin/python tools/eval_loop.py --stage validation
.train/bin/python tools/cnn.py validation
