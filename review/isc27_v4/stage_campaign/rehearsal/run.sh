#!/usr/bin/env bash
set -euo pipefail
review=review/isc27_v4/stage_campaign/rehearsal
hosts='white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4'
all='head:login:compute'
workers='white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4'
run() {
  local limit=$1
  shift
  AMBIT_ANSIBLE_LIMIT="$limit" ./deploy/ansible/run_white_lion_ansible.sh "$@"
}
run "$hosts" "$review/access.yml" > "$review/access.log" 2>&1
case "${2:-all}" in
  all) workflows=(noaa lammps gr4j) ;;
  remaining) workflows=(lammps gr4j) ;;
  gr4j-only) workflows=(gr4j) ;;
  *) exit 64 ;;
esac
for flow in "${workflows[@]}"; do
  tag="f23rh${1:?unique rehearsal window}${flow}"
  out="temp/isc-campaign-shell-$tag"
  mkdir "$out"
  run "$all" deploy/ansible/campaign_storage_preflight.yml -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$out/storage.log" 2>&1
  if [[ ${2:-all} != all ]]; then
    run white-lion-login "$review/review_a1/restore.yml" > "$out/runtime-restore.log" 2>&1
  fi
  /opt/homebrew/bin/python3.11 "$review/prepare.py" "$tag" "$flow"
  run "$all" deploy/ansible/isc_f23_prolog_config.yml -e f23_action=enable -e "f23_tag=$tag" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120 -e f23_name_independent=true > "$out/enable.log" 2>&1
  restore() {
    run "$all" deploy/ansible/isc_f23_prolog_config.yml -e f23_action=restore -e "f23_tag=$tag" > "$out/restore.log" 2>&1
  }
  trap restore EXIT
  run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" -e proxy_phase=begin -e "proxy_evidence_output=$PWD/$out" > "$out/proxy-begin.log" 2>&1
  rc=0
  run "$hosts" deploy/ansible/isc_campaign_shell_control.yml -e "qualification_tag=$tag" -e qualification_observer_stage=stage_f24 -e qualification_subset=rehearsal -e "qualification_bundle=$out/controls.pyz" -e qualification_candidate=review/isc27_v4/stage_campaign/analysis_f25/observer-candidate.json -e qualification_fixture=temp/isc-campaign-shell-f23q02/scientific-fixture.tar.gz > "$out/control.log" 2>&1 || rc=$?
  run "$hosts" deploy/ansible/isc_campaign_proxy_evidence.yml -e "proxy_trial=$tag" -e proxy_phase=end -e "proxy_evidence_output=$PWD/$out" > "$out/proxy-end.log" 2>&1 || rc=$?
  restore
  trap - EXIT
  run "$workers" deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag" > "$out/gates.log" 2>&1 || rc=$?
  run "$hosts" deploy/ansible/isc_campaign_shell_export.yml -e "qualification_tag=$tag" > "$out/export.log" 2>&1 || rc=$?
  if [[ $rc != 0 ]]; then exit "$rc"; fi
  /opt/homebrew/bin/python3.11 - "$out" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1])
result=json.loads((out/'white-lion-login-qualification.json').read_bytes())
if result.get('storage_stop') or result['controller_rc']!=0:
    raise SystemExit('Retained trial stop: inspect qualification receipt')
PY
done
