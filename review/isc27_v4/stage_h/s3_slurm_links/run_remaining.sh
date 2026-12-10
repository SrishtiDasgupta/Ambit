#!/bin/bash
set -eu
cd "$(dirname "$0")/../../../.."
export AMBIT_ANSIBLE_LIMIT=white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4
for slot in s3c-01 s3b-04 s3c-02 s3b-05 s3c-03 s3c-04 s3c-05; do
    log="temp/s3-slurm-links/$slot/dispatch-f2.log"
    (set -C; : > "$log") || exit 1
    rc=0
    ./deploy/ansible/run_white_lion_ansible.sh temp/s3-slurm-links/slot.yml -e "family_name=${slot%-*}" -e "isc_slot=$slot" >> "$log" 2>&1 || rc=$?
    echo "$slot playbook rc=$rc"
    if [[ $rc != 0 && $slot != s3c-* ]]; then exit "$rc"; fi
    /opt/homebrew/bin/python3.11 - "$slot" <<'PY'
import json
from pathlib import Path
import sys
slot = sys.argv[1]
for n in range(1, 5):
    wrapper = json.loads(Path(f"temp/isc-scope/contain/s2-{slot}-result-white-lion-node{n}.json").read_bytes())
    assert wrapper["rc"] == 0
    worker = json.loads(wrapper["stdout"])
    assert worker["restored_idle_hook"] and "parent" in worker["scopes"]
    assert "child" in worker["scopes"] or (slot.startswith("s3c-") and worker["missing_scope"] == "child" and worker["flagged_submissions"])
PY
done
