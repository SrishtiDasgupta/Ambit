#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -lt 1 ]]; then
    echo "usage: run_white_lion_ansible.sh PLAYBOOK [ANSIBLE_ARGUMENT ...]" >&2
    exit 2
fi

flexcluster_root="${FLEXCLUSTER_ROOT:-/Users/di54nuv/CodeBase/flexcluster}"
flexcluster_venv_bin="${FLEXCLUSTER_VENV_BIN:-/Users/di54nuv/.venv/flexcluster/bin}"
flexcluster_config="${FLEXCLUSTER_CONFIG:-${flexcluster_root}/cluster.yml}"
ansible_config="${ANSIBLE_CONFIG:-${flexcluster_root}/ansible.cfg}"
inventory="${flexcluster_root}/ansible/inventory/inventory.py"
ansible_local_temp="${AMBIT_ANSIBLE_LOCAL_TEMP:-${TMPDIR:-/tmp}/ambit-ansible-${UID}}"
ansible_limit="${AMBIT_ANSIBLE_LIMIT:-compute:!white-lion-node-small}"

required_files=(
    "$flexcluster_config"
    "$ansible_config"
    "$inventory"
    "${flexcluster_venv_bin}/python3"
    "${flexcluster_venv_bin}/ansible-playbook"
)
for required in "${required_files[@]}"; do
    if [[ ! -f "$required" ]]; then
        echo "White Lion Ansible prerequisite is missing: $required" >&2
        exit 2
    fi
done

export PATH="${flexcluster_venv_bin}:${PATH}"
export FLEXCLUSTER_CONFIG="$flexcluster_config"
export ANSIBLE_CONFIG="$ansible_config"
export ANSIBLE_HOST_KEY_CHECKING=False
export ANSIBLE_LOCAL_TEMP="$ansible_local_temp"

mkdir -p "$ANSIBLE_LOCAL_TEMP"
chmod 0700 "$ANSIBLE_LOCAL_TEMP"

"${flexcluster_venv_bin}/python3" "$inventory" --validate >/dev/null

exec "${flexcluster_venv_bin}/ansible-playbook" \
    -i "$inventory" \
    --limit "$ansible_limit" \
    "$@"
