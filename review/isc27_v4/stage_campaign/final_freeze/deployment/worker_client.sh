#!/bin/bash
set -eu -o pipefail
d=review/isc27_v4/stage_campaign/final_freeze/deployment
tag=f23worker$(date -u +%s)
out="$d/$tag"
mkdir "$out"
hosts=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
run() { AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run "$d/receiver.yml" -e tag="$tag" -e phase=begin -e campaign_reader_root=/nfshome/ambit-final-releases/33d1ef8f673f00f499c3e66c875a28a22a464e2d > "$out/begin.log" 2>&1
finish() { run "$d/receiver.yml" -e tag="$tag" -e phase=end > "$out/end.log" 2>&1; }
trap finish EXIT
rc=0
run "$d/worker_client.yml" -e tag="$tag" > "$out/client.log" 2>&1 || rc=1
finish
trap - EXIT
run "$d/inspect_receipts.yml" -e tag="$tag" > "$out/readback.log" 2>&1
exit "$rc"
