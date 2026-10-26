#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_topology_fault_qualification_v01.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-topology-fault-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS topology-fault qualification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
task_input="$script_dir/lammps_lj_task_v01.in"
playbook="$script_dir/lammps_topology_fault_qualification_v01.yml"
verifier="$project_root/src/ambit/lammps_topology_fault.py"
verifier_cli="$project_root/src/ambit/lammps_topology_fault_cli.py"

for source in "$task_input" "$playbook" "$verifier" "$verifier_cli"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "LAMMPS topology-fault source must be a regular non-symlink file: $source" >&2
        exit 2
    fi
done

task_input_sha256="$(shasum -a 256 "$task_input" | awk '{print $1}')"
playbook_sha256="$(shasum -a 256 "$playbook" | awk '{print $1}')"
verifier_sha256="$(shasum -a 256 "$verifier" | awk '{print $1}')"
verifier_cli_sha256="$(shasum -a 256 "$verifier_cli" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_topology_fault_qualification_v01.yml" \
    -e "ambit_lammps_fault_qualification_id=$qualification_id" \
    -e "ambit_lammps_fault_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_fault_playbook_sha256=$playbook_sha256" \
    -e "ambit_lammps_fault_verifier_sha256=$verifier_sha256" \
    -e "ambit_lammps_fault_verifier_cli_sha256=$verifier_cli_sha256"
