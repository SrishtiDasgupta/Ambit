#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_task_fixture_qualification_v01.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-task-fixture-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid LAMMPS task-fixture qualification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
task_input="$script_dir/lammps_lj_task_v01.in"
restart_input="$script_dir/lammps_lj_restart_validate_v01.in"
specification="$script_dir/lammps_lj_task_oracle_v01.json"
playbook="$script_dir/lammps_task_fixture_qualification_v01.yml"
oracle="$project_root/src/ambit/lammps_task_oracle.py"
oracle_cli="$project_root/src/ambit/lammps_task_oracle_cli.py"
oracle_codec="$project_root/src/ambit/storage/json_lammps_task_oracle.py"

for source in \
    "$task_input" \
    "$restart_input" \
    "$specification" \
    "$playbook" \
    "$oracle" \
    "$oracle_cli" \
    "$oracle_codec"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "LAMMPS task-fixture source must be a regular non-symlink file: $source" >&2
        exit 2
    fi
done

task_input_sha256="$(shasum -a 256 "$task_input" | awk '{print $1}')"
restart_input_sha256="$(shasum -a 256 "$restart_input" | awk '{print $1}')"
specification_sha256="$(shasum -a 256 "$specification" | awk '{print $1}')"
playbook_sha256="$(shasum -a 256 "$playbook" | awk '{print $1}')"
oracle_sha256="$(shasum -a 256 "$oracle" | awk '{print $1}')"
oracle_cli_sha256="$(shasum -a 256 "$oracle_cli" | awk '{print $1}')"
oracle_codec_sha256="$(shasum -a 256 "$oracle_codec" | awk '{print $1}')"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_task_fixture_qualification_v01.yml" \
    -e "ambit_lammps_task_fixture_qualification_id=$qualification_id" \
    -e "ambit_lammps_task_fixture_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_task_fixture_restart_input_sha256=$restart_input_sha256" \
    -e "ambit_lammps_task_fixture_specification_sha256=$specification_sha256" \
    -e "ambit_lammps_task_fixture_playbook_sha256=$playbook_sha256" \
    -e "ambit_lammps_task_fixture_oracle_sha256=$oracle_sha256" \
    -e "ambit_lammps_task_fixture_oracle_cli_sha256=$oracle_cli_sha256" \
    -e "ambit_lammps_task_fixture_oracle_codec_sha256=$oracle_codec_sha256"
