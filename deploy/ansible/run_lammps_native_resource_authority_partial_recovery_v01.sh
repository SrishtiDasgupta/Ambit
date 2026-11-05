#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_resource_authority_partial_recovery_v01.sh RESOURCE_AUTHORITY_ID QUARANTINE_ID" >&2
    exit 2
fi

resource_authority_id="$1"
quarantine_id="$2"

if [[ ! "$resource_authority_id" =~ ^lammps-native-resource-authority-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native resource authority ID" >&2
    exit 2
fi
if [[ ! "$quarantine_id" =~ ^lammps-native-resource-authority-failed-partial-[0-9]{8}-[0-9]{3}-[0-9]{3}$ ]]; then
    echo "invalid native resource authority quarantine ID" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

AMBIT_ANSIBLE_LIMIT=white-lion-login \
    "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_native_resource_authority_partial_recovery_v01.yml" \
    -e "ambit_lammps_resource_recovery_id=$resource_authority_id" \
    -e "ambit_lammps_resource_recovery_quarantine_id=$quarantine_id"
