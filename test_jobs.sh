set -eu
bash job.sh success /usr/bin/true
bash job.sh failure /usr/bin/false
sleep 1
test "$(cat runs/v1/success.exit)" = 0
test "$(cat runs/v1/failure.exit)" = 1
