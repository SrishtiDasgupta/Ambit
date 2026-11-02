#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_portable_verification_v01.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-portable-verification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS portable verification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_portable_verification_v01.yml"
implementation="$project_root/src/ambit/lammps_portable_verification.py"
cli="$project_root/src/ambit/lammps_portable_verification_cli.py"

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_lammps_portable_qualification_id=$qualification_id" \
    -e "ambit_lammps_portable_implementation_sha256=$(sha256 "$implementation")" \
    -e "ambit_lammps_portable_cli_sha256=$(sha256 "$cli")" \
    -e "ambit_lammps_portable_playbook_sha256=$(sha256 "$playbook")"

