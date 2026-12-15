#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../.." && pwd)
label=${1:?reservation label}; shift
if [[ -z "${AMBIT_WHITE_LION_PROTOCOL_TOKEN:-}" ]]; then
    exec /opt/homebrew/bin/python3.11 "$here/gate.py" "$label" /bin/bash "$here/locked.sh" "$label" "$@"
fi
boundary() {
    AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4 \
        "$repo/deploy/ansible/run_white_lion_ansible.sh" "$here/boundary.yml" -e label="$label" -e phase="$1"
}
boundary begin
set +e
"$@"
rc=$?
set -e
if ! boundary end; then
    touch "$HOME/.local/state/ambit-white-lion-gate/recovery-required"
    exit 75
fi
exit "$rc"
