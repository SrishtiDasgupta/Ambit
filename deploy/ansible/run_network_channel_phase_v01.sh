#!/usr/bin/env bash
# Execute one digest-pinned production network-channel phase from one immutable
# Ansible variable profile.  This is intentionally a thin dispatcher: each
# selected playbook remains the authority for validation and publication.
set -euo pipefail

if [[ "$#" -lt 2 ]]; then
    echo "usage: run_network_channel_phase_v01.sh PHASE PROFILE.yml [PROFILE.yml ...]" >&2
    echo "phases: clean preserve-clean lifecycle preserve-lifecycle bind compatibility" >&2
    exit 2
fi

ansible_limit="${AMBIT_ANSIBLE_LIMIT:-white-lion-node3}"
if [[ "$ansible_limit" != "white-lion-node3" ]]; then
    echo "network-channel phases require AMBIT_ANSIBLE_LIMIT=white-lion-node3" >&2
    exit 2
fi
export AMBIT_ANSIBLE_LIMIT="$ansible_limit"

phase="$1"
shift
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

case "$phase" in
    clean)
        playbook="$script_dir/network_channel_qualification_v01.yml"
        ;;
    preserve-clean|preserve-lifecycle)
        playbook="$script_dir/network_channel_preservation_v01.yml"
        ;;
    lifecycle)
        playbook="$script_dir/network_channel_lifecycle_qualification_v01.yml"
        ;;
    bind)
        playbook="$script_dir/network_channel_qualification_binding_v01.yml"
        ;;
    compatibility)
        playbook="$script_dir/production_compatibility_package_v01.yml"
        ;;
    *)
        echo "unknown network-channel phase: $phase" >&2
        exit 2
        ;;
esac

extra_vars=()
for profile in "$@"; do
    if [[ ! -f "$profile" || -L "$profile" ]]; then
        echo "network-channel profile must be a regular non-symlink file: $profile" >&2
        exit 2
    fi
    if [[ "$profile" != /* ]]; then
        profile="$(cd -- "$(dirname -- "$profile")" && pwd -P)/$(basename -- "$profile")"
    fi
    extra_vars+=(-e "@$profile")
done

exec "$script_dir/run_white_lion_ansible.sh" "$playbook" "${extra_vars[@]}"
