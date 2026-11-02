#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 3 ]]; then
    echo "usage: run_lammps_native_lifecycle_qualification_v01.sh QUALIFICATION_ID COMPATIBILITY_EPOCH ABSOLUTE_VARS_FILE" >&2
    exit 2
fi

qualification_id="$1"
compatibility_epoch="$2"
vars_file="$3"
if [[ ! "$qualification_id" =~ ^lammps-native-lifecycle-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS native lifecycle qualification ID: $qualification_id" >&2
    exit 2
fi
if [[ ! "$compatibility_epoch" =~ ^compatibility-sha256:[0-9a-f]{64}$ ]]; then
    echo "invalid compatibility epoch" >&2
    exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "native lifecycle vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
playbook="$script_dir/lammps_native_lifecycle_qualification_v01.yml"
remote_playbook=/nfshome/user_srishti/Ambit/Ambit/deploy/ansible/lammps_native_lifecycle_qualification_v01.yml
playbook_sha256="$(shasum -a 256 "$playbook" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-login"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "@$vars_file" \
    -e "ambit_lammps_native_lifecycle_qualification_id=$qualification_id" \
    -e "ambit_lammps_native_lifecycle_compatibility_epoch=$compatibility_epoch" \
    -e "ambit_lammps_native_lifecycle_playbook=$remote_playbook" \
    -e "ambit_lammps_native_lifecycle_playbook_sha256=$playbook_sha256"

