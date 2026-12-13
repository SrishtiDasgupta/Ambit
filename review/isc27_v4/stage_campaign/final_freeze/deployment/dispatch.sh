#!/bin/bash
set -euo pipefail
slot=${1:?one scheduled slot required}
d=review/isc27_v4/stage_campaign/final_freeze/deployment
python3 "$d/../release.py" >/dev/null
revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_revision"])' "$d/reader-package.json")
export AMBIT_FINAL_READER_ROOT="/nfshome/ambit-final-releases/$revision"
python3 - "$d/campaign-hold.json" "$slot" <<'PYHOLD'
import json
import sys
with open(sys.argv[1]) as file:
    hold = json.load(file)
if hold.get("authorized_slot",sys.argv[2]) != sys.argv[2] or hold["paused"] is not False:
    sys.exit("Campaign paused for review. " + hold["reason"])
PYHOLD
previous=$(python3 "$d/gates.py" "$d/../schedule.json" "$slot")
run() { local hosts=$1; shift; AMBIT_ANSIBLE_LIMIT="$hosts" ./deploy/ansible/run_white_lion_ansible.sh "$@"; }
run white-lion-login "$d/install.yml"
run head:login:compute "$d/dispatch.yml" -e slot="$slot" -e previous="$previous" -e campaign_reader_root="$AMBIT_FINAL_READER_ROOT"
bash "$d/close.sh" "$slot"
