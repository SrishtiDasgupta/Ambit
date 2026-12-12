#!/bin/bash
set -euo pipefail
d=review/isc27_v4/stage_campaign/final_freeze/deployment
tag=f23recv$(date -u +%s)
out="$d/$tag"
mkdir "$out"
hosts=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4
run() { AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run "$d/receiver.yml" -e tag="$tag" -e phase=begin -e campaign_reader_root="${AMBIT_FINAL_READER_ROOT:?}" > "$out/begin.log" 2>&1
finish() { run "$d/receiver.yml" -e tag="$tag" -e phase=end > "$out/end.log" 2>&1; }
trap finish EXIT
run "$d/ownership_control.yml" -e tag="$tag" > "$out/controls.log" 2>&1
finish
trap - EXIT
