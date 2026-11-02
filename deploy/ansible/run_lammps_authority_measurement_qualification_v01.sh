#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_authority_measurement_qualification_v01.sh QUALIFICATION_ID VARS_FILE" >&2
    exit 2
fi
qualification_id="$1"
vars_file="$2"
if [[ ! "$qualification_id" =~ ^lammps-authority-measurement-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid qualification ID: $qualification_id" >&2; exit 2
fi
if [[ "$vars_file" != /* ]]; then
    echo "vars file must be absolute" >&2; exit 2
fi
if [[ ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2; exit 2
fi
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
root="$(cd -- "$script_dir/../.." && pwd -P)"
sha256() { shasum -a 256 "$1" | awk '{print $1}'; }
AMBIT_ANSIBLE_LIMIT=white-lion-node3; export AMBIT_ANSIBLE_LIMIT
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_authority_measurement_qualification_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_authority_qualification_id=$qualification_id" \
    -e "ambit_lammps_authority_qualification_sha256=$(sha256 "$root/src/ambit/lammps_authority_measurement_qualification.py")" \
    -e "ambit_lammps_authority_cli_sha256=$(sha256 "$root/src/ambit/lammps_authority_measurement_qualification_cli.py")" \
    -e "ambit_lammps_authority_projector_sha256=$(sha256 "$root/src/ambit/authority_observation_projection.py")" \
    -e "ambit_lammps_authority_assembler_sha256=$(sha256 "$root/src/ambit/authority_observation_assembly_package.py")" \
    -e "ambit_lammps_authority_evaluator_sha256=$(sha256 "$root/src/ambit/task_authority_evaluator.py")" \
    -e "ambit_lammps_authority_reconstructor_sha256=$(sha256 "$root/src/ambit/workflow_state_reconstruction.py")" \
    -e "ambit_lammps_authority_measurer_sha256=$(sha256 "$root/src/ambit/authority_measurement.py")"

