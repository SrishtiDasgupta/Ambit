#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_mpi_runtime_qualification_v02.sh QUALIFICATION_ID BUILD_PROVENANCE_SHA256" >&2
    exit 2
fi

qualification_id="$1"
build_provenance_sha256="$2"
if [[ ! "$qualification_id" =~ ^lammps-mpi-runtime-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid final LAMMPS MPI qualification ID: $qualification_id" >&2
    exit 2
fi
if [[ ! "$build_provenance_sha256" =~ ^[0-9a-f]{64}$ ]]; then
    echo "invalid LAMMPS image build provenance digest" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
input="$script_dir/lammps_mpi_smoke_v02.in"
playbook="$script_dir/lammps_mpi_runtime_qualification_v02.yml"
for source in "$input" "$playbook"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "final LAMMPS MPI source is unsafe: $source" >&2
        exit 2
    fi
done

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_lammps_mpi_v2_qualification_id=$qualification_id" \
    -e "ambit_lammps_mpi_v2_input_sha256=$(sha256 "$input")" \
    -e "ambit_lammps_mpi_v2_playbook_sha256=$(sha256 "$playbook")" \
    -e "ambit_lammps_mpi_v2_build_provenance_sha256=$build_provenance_sha256"
