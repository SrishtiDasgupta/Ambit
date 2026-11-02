#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 4 ]]; then
    echo "usage: run_lammps_experiment_epoch_admission_v01.sh EPOCH_ID COMPATIBILITY_EPOCH EXPECTED_DISPOSITION VARS_FILE" >&2
    exit 2
fi

epoch_id="$1"
compatibility_epoch="$2"
expected_disposition="$3"
vars_file="$4"
if [[ ! "$epoch_id" =~ ^lammps-experiment-epoch-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS experiment epoch ID: $epoch_id" >&2
    exit 2
fi
if [[ ! "$compatibility_epoch" =~ ^compatibility-sha256:[0-9a-f]{64}$ ]]; then
    echo "invalid compatibility epoch: $compatibility_epoch" >&2
    exit 2
fi
if [[ "$expected_disposition" != "blocked" && "$expected_disposition" != "experiment-ready" ]]; then
    echo "invalid expected disposition: $expected_disposition" >&2
    exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_experiment_epoch_admission_v01.yml"
adapter="$project_root/src/ambit/lammps_experiment_epoch_admission.py"
package="$project_root/src/ambit/lammps_experiment_epoch_admission_package.py"
readiness_package="$project_root/src/ambit/experiment_readiness_package.py"
cli="$project_root/src/ambit/lammps_experiment_epoch_admission_cli.py"
evaluator="$project_root/src/ambit/experiment_readiness.py"

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

AMBIT_ANSIBLE_LIMIT=white-lion-node3
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "@$vars_file" \
    -e "ambit_lammps_epoch_id=$epoch_id" \
    -e "ambit_lammps_epoch_compatibility_epoch=$compatibility_epoch" \
    -e "ambit_lammps_epoch_expected_disposition=$expected_disposition" \
    -e "ambit_lammps_epoch_adapter_sha256=$(sha256 "$adapter")" \
    -e "ambit_lammps_epoch_package_sha256=$(sha256 "$package")" \
    -e "ambit_lammps_epoch_readiness_package_sha256=$(sha256 "$readiness_package")" \
    -e "ambit_lammps_epoch_cli_sha256=$(sha256 "$cli")" \
    -e "ambit_lammps_epoch_evaluator_sha256=$(sha256 "$evaluator")"
