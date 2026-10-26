#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_mpi_runtime_qualification_v01.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-mpi-runtime-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS MPI runtime qualification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
input="$script_dir/lammps_mpi_smoke_v01.in"
playbook="$script_dir/lammps_mpi_runtime_qualification_v01.yml"
if [[ ! -f "$input" || -L "$input" ]]; then
    echo "LAMMPS MPI smoke input must be a regular non-symlink file" >&2
    exit 2
fi
if [[ ! -f "$playbook" || -L "$playbook" ]]; then
    echo "LAMMPS MPI runtime playbook must be a regular non-symlink file" >&2
    exit 2
fi
input_sha256="$(shasum -a 256 "$input" | awk '{print $1}')"
playbook_sha256="$(shasum -a 256 "$playbook" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_mpi_runtime_qualification_v01.yml" \
    -e "ambit_lammps_mpi_runtime_qualification_id=$qualification_id" \
    -e "ambit_lammps_mpi_runtime_input_sha256=$input_sha256" \
    -e "ambit_lammps_mpi_runtime_playbook_sha256=$playbook_sha256"
