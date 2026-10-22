#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: $0 BUILD_ID" >&2
    exit 2
fi

build_id="$1"
if [[ ! "$build_id" =~ ^lammps-mpi-sif-build-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS MPI image build ID: $build_id" >&2
    exit 2
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
definition="$script_dir/lammps_mpi_qualification_v01.def"
definition_sha256="$(shasum -a 256 "$definition" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_mpi_image_build_v01.yml" \
    -e "ambit_lammps_image_build_id=$build_id" \
    -e "ambit_lammps_image_definition_sha256=$definition_sha256"
