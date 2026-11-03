#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_rank_process_binding_v01.sh BINDING_ID VARS_FILE" >&2
    exit 2
fi
binding_id="$1"
vars_file="$2"
if [[ ! "$binding_id" =~ ^lammps-native-rank-process-binding-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid binding ID: $binding_id" >&2
    exit 2
fi
if [[ "$vars_file" != /* ]]; then
    echo "vars file must be absolute" >&2
    exit 2
fi
if [[ ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
AMBIT_ANSIBLE_LIMIT=white-lion-node3
export AMBIT_ANSIBLE_LIMIT
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_native_rank_process_binding_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_rank_process_id=$binding_id"
