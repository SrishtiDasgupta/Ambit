#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_evidence_import_ownership_recovery_v01.sh IMPORT_ID /ABSOLUTE/VARS.yml" >&2
    exit 2
fi

import_id="$1"
vars_file="$2"
if [[ ! "$import_id" =~ ^lammps-native-evidence-import-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "native import ID is invalid" >&2
    exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi
vars_file="$(realpath "$vars_file")"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_native_evidence_import_ownership_recovery_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_native_import_recovery_id=$import_id"
