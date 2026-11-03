#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_native_stream_canonicalization_v01.sh CANONICALIZATION_ID VARS_FILE" >&2
    exit 2
fi
canonicalization_id="$1"
vars_file="$2"
if [[ ! "$canonicalization_id" =~ ^lammps-native-stream-canonicalization-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid canonicalization ID: $canonicalization_id" >&2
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
    "$script_dir/lammps_native_stream_canonicalization_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_native_stream_id=$canonicalization_id"
