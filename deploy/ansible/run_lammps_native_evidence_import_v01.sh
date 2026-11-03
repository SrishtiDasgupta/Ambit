#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_evidence_import_v01.sh IMPORT_ID /ABSOLUTE/VARS.yml" >&2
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
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_native_evidence_import_v01.yml"
authority_contract="$script_dir/lammps_task_authority_contract_v01.json"
authority_contract_sha256="$(shasum -a 256 "$authority_contract" | awk '{print $1}')"
remote_authority_contract="/nfshome/user_srishti/Ambit/Ambit/deploy/ansible/lammps_task_authority_contract_v01.json"
output="$project_root/temp/${import_id}.log"
if [[ -e "$output" || -L "$output" ]]; then
    echo "retained native import log already exists: $output" >&2
    exit 2
fi
mkdir -p "$project_root/temp"

AMBIT_ANSIBLE_LIMIT=white-lion-login
export AMBIT_ANSIBLE_LIMIT
"$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "@$vars_file" \
    -e "ambit_lammps_native_import_id=$import_id" \
    -e "ambit_lammps_native_import_task_authority_contract=$remote_authority_contract" \
    -e "ambit_lammps_native_import_task_authority_contract_sha256=$authority_contract_sha256" \
    | tee "$output"

echo "native_import_log=$output"
echo "verification=pass"
