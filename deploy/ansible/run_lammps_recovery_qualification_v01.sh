#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 3 ]]; then
    echo "usage: run_lammps_recovery_qualification_v01.sh RECOVERY_ID FAULT_ID SUCCESS_ID" >&2
    exit 2
fi

recovery_id="$1"
fault_id="$2"
success_id="$3"
if [[ ! "$recovery_id" =~ ^lammps-recovery-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS recovery qualification ID: $recovery_id" >&2
    exit 2
fi
if [[ ! "$fault_id" =~ ^lammps-topology-fault-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS fault qualification ID: $fault_id" >&2
    exit 2
fi
if [[ ! "$success_id" =~ ^lammps-task-fixture-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS success qualification ID: $success_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
recovery_playbook="$script_dir/lammps_recovery_qualification_v01.yml"
fault_playbook="$script_dir/lammps_topology_fault_qualification_v01.yml"
fixture_playbook="$script_dir/lammps_task_fixture_qualification_v01.yml"
task_input="$script_dir/lammps_lj_task_v01.in"
restart_input="$script_dir/lammps_lj_restart_validate_v01.in"
specification="$script_dir/lammps_lj_task_oracle_v01.json"
fault_verifier="$project_root/src/ambit/lammps_topology_fault.py"
fault_verifier_cli="$project_root/src/ambit/lammps_topology_fault_cli.py"
oracle="$project_root/src/ambit/lammps_task_oracle.py"
oracle_cli="$project_root/src/ambit/lammps_task_oracle_cli.py"
oracle_codec="$project_root/src/ambit/storage/json_lammps_task_oracle.py"

for source in "$recovery_playbook" "$fault_playbook" "$fixture_playbook" \
    "$task_input" "$restart_input" "$specification" "$fault_verifier" \
    "$fault_verifier_cli" "$oracle" "$oracle_cli" "$oracle_codec"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "LAMMPS recovery source must be a regular non-symlink file: $source" >&2
        exit 2
    fi
done

recovery_playbook_sha256="$(shasum -a 256 "$recovery_playbook" | awk '{print $1}')"
fault_playbook_sha256="$(shasum -a 256 "$fault_playbook" | awk '{print $1}')"
fixture_playbook_sha256="$(shasum -a 256 "$fixture_playbook" | awk '{print $1}')"
task_input_sha256="$(shasum -a 256 "$task_input" | awk '{print $1}')"
restart_input_sha256="$(shasum -a 256 "$restart_input" | awk '{print $1}')"
specification_sha256="$(shasum -a 256 "$specification" | awk '{print $1}')"
fault_verifier_sha256="$(shasum -a 256 "$fault_verifier" | awk '{print $1}')"
fault_verifier_cli_sha256="$(shasum -a 256 "$fault_verifier_cli" | awk '{print $1}')"
oracle_sha256="$(shasum -a 256 "$oracle" | awk '{print $1}')"
oracle_cli_sha256="$(shasum -a 256 "$oracle_cli" | awk '{print $1}')"
oracle_codec_sha256="$(shasum -a 256 "$oracle_codec" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$recovery_playbook" \
    -e "ambit_lammps_recovery_qualification_id=$recovery_id" \
    -e "ambit_lammps_recovery_fault_id=$fault_id" \
    -e "ambit_lammps_recovery_success_id=$success_id" \
    -e "ambit_lammps_recovery_playbook_sha256=$recovery_playbook_sha256" \
    -e "ambit_lammps_fault_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_fault_playbook_sha256=$fault_playbook_sha256" \
    -e "ambit_lammps_fault_verifier_sha256=$fault_verifier_sha256" \
    -e "ambit_lammps_fault_verifier_cli_sha256=$fault_verifier_cli_sha256" \
    -e "ambit_lammps_task_fixture_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_task_fixture_restart_input_sha256=$restart_input_sha256" \
    -e "ambit_lammps_task_fixture_specification_sha256=$specification_sha256" \
    -e "ambit_lammps_task_fixture_playbook_sha256=$fixture_playbook_sha256" \
    -e "ambit_lammps_task_fixture_oracle_sha256=$oracle_sha256" \
    -e "ambit_lammps_task_fixture_oracle_cli_sha256=$oracle_cli_sha256" \
    -e "ambit_lammps_task_fixture_oracle_codec_sha256=$oracle_codec_sha256"
