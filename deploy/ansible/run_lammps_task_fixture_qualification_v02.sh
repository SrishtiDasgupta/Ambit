#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 ]]; then
    echo "usage: run_lammps_task_fixture_qualification_v02.sh QUALIFICATION_ID" >&2
    exit 2
fi

qualification_id="$1"
if [[ ! "$qualification_id" =~ ^lammps-task-fixture-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid final LAMMPS task-fixture qualification ID: $qualification_id" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
input="$script_dir/lammps_lj_task_v02.in"
restart="$script_dir/lammps_lj_restart_validate_v02.in"
specification="$script_dir/lammps_lj_task_oracle_v02.json"
contract="$script_dir/lammps_workflow_tool_contract_v02.json"
playbook="$script_dir/lammps_task_fixture_qualification_v02.yml"
oracle="$project_root/src/ambit/lammps_task_oracle.py"
oracle_cli="$project_root/src/ambit/lammps_task_oracle_cli.py"
oracle_codec="$project_root/src/ambit/storage/json_lammps_task_oracle.py"

for source in \
    "$input" "$restart" "$specification" "$contract" "$playbook" \
    "$oracle" "$oracle_cli" "$oracle_codec"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "final LAMMPS fixture source is unsafe: $source" >&2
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
    -e "ambit_lammps_v2_qualification_id=$qualification_id" \
    -e "ambit_lammps_v2_input_sha256=$(sha256 "$input")" \
    -e "ambit_lammps_v2_restart_sha256=$(sha256 "$restart")" \
    -e "ambit_lammps_v2_specification_sha256=$(sha256 "$specification")" \
    -e "ambit_lammps_v2_contract_sha256=$(sha256 "$contract")" \
    -e "ambit_lammps_v2_playbook_sha256=$(sha256 "$playbook")" \
    -e "ambit_lammps_v2_oracle_sha256=$(sha256 "$oracle")" \
    -e "ambit_lammps_v2_oracle_cli_sha256=$(sha256 "$oracle_cli")" \
    -e "ambit_lammps_v2_oracle_codec_sha256=$(sha256 "$oracle_codec")"
