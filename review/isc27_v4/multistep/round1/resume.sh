#!/bin/bash
set -euo pipefail
repo=$PWD
slot=h-v4-gr4j-81
old=isc-campaign-shell-f23r11797260973
work="$repo/temp/multi-round-one-dispatch"
round=review/isc27_v4/multistep/round1
d=review/isc27_v4/stage_campaign/final_freeze/deployment
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$round/resume.yml"
cd "$work"
python3 "$round/verify.py"
mkdir -p temp/pre-agent-attempts
if [[ -d temp/$old ]]; then mv "temp/$old" "temp/pre-agent-attempts/$old"; fi
[[ -d temp/pre-agent-attempts/$old ]]
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/install.yml"
AMBIT_ANSIBLE_LIMIT=head:login:compute ./deploy/ansible/run_white_lion_ansible.sh "$d/preflight.yml" -e slot="$slot"
reader=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["commit"])' "$round/reader.json")
export AMBIT_FINAL_READER_ROOT="/nfshome/ambit-final-releases/$reader"
bash "$d/run.sh" "$slot"
bash "$d/close.sh" "$slot"
