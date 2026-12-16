#!/bin/bash
set -euo pipefail
out=${1:?qualification output}
tag=f23watch$(date -u +%s)
here=review/isc27_v4/delegation_suite/final
run() { local limit=$1; shift; AMBIT_ANSIBLE_LIMIT=$limit ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
config() { run head:login:compute deploy/ansible/isc_f23_prolog_config.yml -e "f23_tag=$tag" -e "f23_action=$1" -e f23_mode=gate -e f23_uid=39200065 -e f23_watchdog_seconds=120; }
run white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4 "$here/rotate.yml" > "$out/watchdog-relocate.log" 2>&1
run head:login:compute "$here/storage.yml" > "$out/watchdog-storage.log" 2>&1
trap 'config restore > "$out/watchdog-restore.log" 2>&1' EXIT
config enable > "$out/watchdog-enable.log" 2>&1
run white-lion-login "$here/../readiness/watchdog.yml" -e "tag=$tag" > "$out/watchdog-job.log" 2>&1
run white-lion-node3 deploy/ansible/isc_f23_prolog_receipts.yml -e "f23_tag=$tag" > "$out/watchdog-export.log" 2>&1
/opt/homebrew/bin/python3.11 - "$here" "$out" "$tag" <<'PY'
import json,re,sys
from pathlib import Path
src,out,tag=sys.argv[1:]
sys.path.insert(0,src)
from verify_window import fail_open_control
out=Path(out)
record=json.loads(Path('temp/isc-f23-prolog',tag+'-gates-white-lion-node3.json').read_bytes())
jobs=set(re.findall(r'(\d+)\|COMPLETED\|0:0\|',(out/'watchdog-job.log').read_text()))
if len(jobs)!=1:raise ValueError('watchdog job completion unverified')
record['job']=jobs.pop()
fail_open_control(record['receipts'],record['ready'],record['job'])
with (out/'gate-fail-open.json').open('x') as f:json.dump(record,f,indent=2)
PY
