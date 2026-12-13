#!/bin/bash
set -euo pipefail
slot=${1:?scheduled slot ID}
tag="f23r1$(date -u +%s)"
out="$PWD/temp/isc-campaign-shell-$tag"
mkdir -p "$PWD/temp/isc-f23-prolog"
mkdir -m 0700 "$out"
printf 'Capture tag %s for %s\n' "$tag" "$slot"
review=review/isc27_v4/stage_campaign
workers=white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
hosts="white-lion-login,$workers"
all=head:login:compute
run() { local limit=$1; shift; AMBIT_ANSIBLE_LIMIT="$limit" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run "$all" deploy/ansible/campaign_storage_preflight.yml -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$out/storage.log" 2>&1
python3 "$review/final_freeze/deployment/final_control.py" "$out/final-control.yml"
python3 "$review/final_freeze/deployment/prepare.py" "$slot" "$tag" "$out/storage.log"
minutes=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["partition_minutes"])' "$out/launch.json")
cohort_args=(-e f23_mode=gate)
if [[ "$minutes" != UNLIMITED ]]; then cohort_args+=(-e "f23_campaign_minutes=$minutes"); fi
run "$all" deploy/ansible/isc_f23_prolog_config.yml "${cohort_args[@]}" -e f23_action=enable -e f23_tag="$tag" -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true > "$out/enable.log" 2>&1
restore() { run "$all" deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e f23_tag="$tag" > "$out/restore.log" 2>&1; }
trap restore EXIT
rc=0
receiver="$review/final_freeze/deployment/receiver.yml"
run "$hosts" "$receiver" -e tag="$tag" -e phase=begin -e slot="$slot" -e writable_inventory=true -e campaign_reader_root="$AMBIT_FINAL_READER_ROOT" > "$out/receiver-begin.log" 2>&1
finish() {
  local receiver_rc=0 restore_rc=0
  run "$hosts" "$receiver" -e tag="$tag" -e phase=end > "$out/receiver-end.log" 2>&1 || receiver_rc=$?
  restore || restore_rc=$?
  (( receiver_rc == 0 && restore_rc == 0 ))
}
trap finish EXIT
run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e proxy_trial="$tag" -e proxy_phase=begin -e proxy_evidence_output="$out" > "$out/proxy-begin.log" 2>&1
run "$hosts" "$out/final-control.yml" -e campaign_slot="$slot" -e qualification_controller_slice=true -e qualification_tag="$tag" -e qualification_observer_stage=stage_f24 -e qualification_subset=rehearsal -e qualification_bundle="temp/isc-campaign-shell-$tag/controls.pyz" -e qualification_candidate="$review/final_freeze/deployment/capture.json" > "$out/control.log" 2>&1 || rc=$?
run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e proxy_trial="$tag" -e proxy_phase=end -e proxy_evidence_output="$out" > "$out/proxy-end.log" 2>&1 || rc=$?
finish || rc=1
trap - EXIT
run "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e f23_tag="$tag" > "$out/gates.log" 2>&1 || rc=$?
run "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e qualification_tag="$tag" > "$out/export.log" 2>&1 || rc=$?
if (( rc )); then exit "$rc"; fi
python3 - "$out" <<'PY'
import json,sys
from pathlib import Path
r=json.loads((Path(sys.argv[1])/'white-lion-login-qualification.json').read_bytes())
if r.get('controller_rc') != 0 or r.get('storage_stop'):
    raise SystemExit('Controller closure requires review')
PY
run white-lion-login "$review/round1/handoff/journal.yml" -e slot="$slot" -e output="$out" > "$out/journal.log" 2>&1
