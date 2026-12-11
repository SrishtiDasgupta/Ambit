#!/usr/bin/env bash
# Dispatch one previously authorized trial only after a fresh site-wide storage check.
set -euo pipefail

if [[ $# -lt 2 ]]; then
    printf 'Usage: %s NEW_STORAGE_LOG TRIAL_PLAYBOOK [ANSIBLE_ARGS...]\n' "$0" >&2
    exit 64
fi

wrapper="$(cd -- "$(dirname -- "$0")" && pwd -P)/run_white_lion_ansible.sh"
receipt=$1
shift
(
    set -o noclobber
    AMBIT_ANSIBLE_LIMIT='head:login:compute' "$wrapper" \
        deploy/ansible/campaign_storage_preflight.yml \
        -e campaign_require_storage=true -e campaign_expected_storage_hosts=19 \
        -e observer_free_minimum=2147483648 -e shared_free_minimum=10737418240 > "$receipt"
) || {
    printf 'Campaign paused before dispatch. Review %s\n' "$receipt" >&2
    exit 75
}
AMBIT_ANSIBLE_LIMIT='white-lion-login,white-lion-node1,white-lion-node2,white-lion-node3,white-lion-node4' \
    exec "$wrapper" "$@"
