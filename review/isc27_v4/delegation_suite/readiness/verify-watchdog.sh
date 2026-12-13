#!/bin/bash
set -euo pipefail
d=review/isc27_v4/delegation_suite/readiness
tag=f23watch$(date -u +%s)
printf '%s\n' "$tag" > "$d/watchdog-tag"
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
config() { run head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e "f23_tag=$tag" -e "f23_action=$1" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120; }
config enable > "$d/watchdog-enable.log" 2>&1
trap 'config restore > "$d/watchdog-restore.log" 2>&1' EXIT
run white-lion-login "$d/watchdog.yml" -e "tag=$tag" > "$d/watchdog-job.log" 2>&1
run white-lion-node3 deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag" > "$d/watchdog-export.log" 2>&1
cp "temp/isc-f23-prolog/$tag-gates-white-lion-node3.json" "$d/watchdog-gate.json"
