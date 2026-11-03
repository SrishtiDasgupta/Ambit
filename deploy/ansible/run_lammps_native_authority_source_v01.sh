#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_authority_source_v01.sh SOURCE_ID /ABSOLUTE/VARS.yml" >&2
    exit 2
fi

source_id="$1"
vars_file="$2"
if [[ ! "$source_id" =~ ^lammps-native-authority-source-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "native authority source ID is invalid" >&2
    exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi
vars_file="$(realpath "$vars_file")"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
output="$project_root/temp/${source_id}.log"
if [[ -e "$output" || -L "$output" ]]; then
    echo "retained native authority source log already exists: $output" >&2
    exit 2
fi
mkdir -p "$project_root/temp"

AMBIT_ANSIBLE_LIMIT=white-lion-login
export AMBIT_ANSIBLE_LIMIT
"$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_native_authority_source_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_native_authority_source_id=$source_id" \
    | tee "$output"

echo "authority_source_log=$output"
echo "verification=pass"
