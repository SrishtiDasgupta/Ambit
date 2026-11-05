#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 1 && "$#" -ne 2 ]]; then
    echo "usage: run_lammps_deterministic_controller_qualification_v01.sh QUALIFICATION_ID [CAPTURE_PROFILE]" >&2
    exit 2
fi

qualification_id="$1"
capture_profile="${2:-}"
negative_probe="${AMBIT_LAMMPS_CONTROLLER_NEGATIVE_PROBE:-0}"
concurrency_probe="${AMBIT_LAMMPS_CONTROLLER_CONCURRENCY_PROBE:-0}"
if [[ ! "$qualification_id" =~ ^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid deterministic-controller qualification ID: $qualification_id" >&2
    exit 2
fi
if [[ -n "$capture_profile" && ( "$capture_profile" != /* || ! -f "$capture_profile" || -L "$capture_profile" ) ]]; then
    echo "capture profile must be an absolute regular non-symlink file" >&2
    exit 2
fi
if [[ "$negative_probe" != "0" && "$negative_probe" != "1" ]]; then
    echo "invalid deterministic-controller negative probe selector: $negative_probe" >&2
    exit 2
fi
if [[ "$concurrency_probe" != "0" && "$concurrency_probe" != "1" ]]; then
    echo "invalid deterministic-controller concurrency probe selector: $concurrency_probe" >&2
    exit 2
fi
if [[ "$negative_probe" == "1" && "$concurrency_probe" == "1" ]]; then
    echo "deterministic-controller qualification probes are mutually exclusive" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_deterministic_controller_qualification_v01.yml"
controller_cli="$project_root/src/ambit/lammps_deterministic_controller_cli.py"
controller="$project_root/src/ambit/lammps_deterministic_controller.py"
scheduler="$project_root/src/ambit/lammps_workflow_scheduler_linux.py"
backend="$project_root/src/ambit/lammps_workflow_backend_linux.py"
attempt="$project_root/src/ambit/lammps_workflow_attempt_linux.py"
harness="$project_root/src/ambit/lammps_workflow_harness.py"
protocol="$project_root/src/ambit/lammps_workflow_protocol.py"
normalizer="$project_root/src/ambit/controller_scheduler_operation_normalizer.py"
validator="$project_root/src/ambit/lammps_task_oracle.py"
system_prompt="$script_dir/ambit_system_prompt_v01.txt"
task_prompt="$script_dir/lammps_task_prompt_v01.txt"
tool_contract="$script_dir/lammps_workflow_tool_contract_v02.json"
authority_contract="$script_dir/lammps_task_authority_contract_v01.json"
authority_binding_plan="$script_dir/lammps_dynamic_authority_binding_plan_v01.json"
authority_resource_policy="$script_dir/lammps_authority_resource_policy_v01.json"
authority_profile="$project_root/src/ambit/dynamic_authority_binding_profile.py"
authority_profile_cli="$project_root/src/ambit/dynamic_authority_binding_profile_cli.py"
state_machine="$script_dir/lammps_workflow_state_machine_v02.json"
task_input="$script_dir/lammps_lj_task_v02.in"
restart_input="$script_dir/lammps_lj_restart_validate_v02.in"
specification="$script_dir/lammps_lj_task_oracle_v02.json"

sources=(
    "$playbook"
    "$controller_cli"
    "$controller"
    "$scheduler"
    "$backend"
    "$attempt"
    "$harness"
    "$protocol"
    "$normalizer"
    "$validator"
    "$system_prompt"
    "$task_prompt"
    "$tool_contract"
    "$authority_contract"
    "$authority_binding_plan"
    "$authority_resource_policy"
    "$authority_profile"
    "$authority_profile_cli"
    "$state_machine"
    "$task_input"
    "$restart_input"
    "$specification"
)
for source in "${sources[@]}"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "controller source must be a regular non-symlink file: $source" >&2
        exit 2
    fi
done

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

playbook_sha256="$(sha256 "$playbook")"
controller_cli_sha256="$(sha256 "$controller_cli")"
controller_sha256="$(sha256 "$controller")"
scheduler_sha256="$(sha256 "$scheduler")"
backend_sha256="$(sha256 "$backend")"
attempt_sha256="$(sha256 "$attempt")"
harness_sha256="$(sha256 "$harness")"
protocol_sha256="$(sha256 "$protocol")"
normalizer_sha256="$(sha256 "$normalizer")"
validator_sha256="$(sha256 "$validator")"
system_prompt_sha256="$(sha256 "$system_prompt")"
task_prompt_sha256="$(sha256 "$task_prompt")"
tool_contract_sha256="$(sha256 "$tool_contract")"
authority_contract_sha256="$(sha256 "$authority_contract")"
authority_binding_plan_sha256="$(sha256 "$authority_binding_plan")"
authority_resource_policy_sha256="$(sha256 "$authority_resource_policy")"
authority_profile_sha256="$(sha256 "$authority_profile")"
authority_profile_cli_sha256="$(sha256 "$authority_profile_cli")"
state_machine_sha256="$(sha256 "$state_machine")"
task_input_sha256="$(sha256 "$task_input")"
restart_input_sha256="$(sha256 "$restart_input")"
specification_sha256="$(sha256 "$specification")"

AMBIT_ANSIBLE_LIMIT="white-lion-login"
export AMBIT_ANSIBLE_LIMIT

ansible_arguments=(
    "$playbook" \
    -e "ambit_lammps_controller_qualification_id=$qualification_id" \
    -e "ambit_lammps_controller_scheduler_cluster=white-lion" \
    -e "ambit_lammps_controller_playbook_sha256=$playbook_sha256" \
    -e "ambit_lammps_controller_cli_sha256=$controller_cli_sha256" \
    -e "ambit_lammps_controller_implementation_sha256=$controller_sha256" \
    -e "ambit_lammps_controller_scheduler_sha256=$scheduler_sha256" \
    -e "ambit_lammps_controller_backend_sha256=$backend_sha256" \
    -e "ambit_lammps_controller_attempt_sha256=$attempt_sha256" \
    -e "ambit_lammps_controller_harness_sha256=$harness_sha256" \
    -e "ambit_lammps_controller_protocol_sha256=$protocol_sha256" \
    -e "ambit_lammps_controller_normalizer_sha256=$normalizer_sha256" \
    -e "ambit_lammps_controller_validator_sha256=$validator_sha256" \
    -e "ambit_lammps_controller_system_prompt_sha256=$system_prompt_sha256" \
    -e "ambit_lammps_controller_task_prompt_sha256=$task_prompt_sha256" \
    -e "ambit_lammps_controller_tool_contract_sha256=$tool_contract_sha256" \
    -e "ambit_lammps_controller_authority_contract_sha256=$authority_contract_sha256" \
    -e "ambit_lammps_controller_authority_binding_plan_sha256=$authority_binding_plan_sha256" \
    -e "ambit_lammps_controller_authority_resource_policy_sha256=$authority_resource_policy_sha256" \
    -e "ambit_lammps_controller_authority_profile_sha256=$authority_profile_sha256" \
    -e "ambit_lammps_controller_authority_profile_cli_sha256=$authority_profile_cli_sha256" \
    -e "ambit_lammps_controller_state_machine_sha256=$state_machine_sha256" \
    -e "ambit_lammps_controller_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_controller_restart_input_sha256=$restart_input_sha256" \
    -e "ambit_lammps_controller_specification_sha256=$specification_sha256"
)
if [[ -n "$capture_profile" ]]; then
    ansible_arguments+=("-e" "@$capture_profile")
fi
if [[ "$negative_probe" == "1" ]]; then
    ansible_arguments+=(
        "-e"
        "ambit_lammps_controller_negative_probe=true"
    )
fi
if [[ "$concurrency_probe" == "1" ]]; then
    ansible_arguments+=(
        "-e"
        "ambit_lammps_controller_concurrency_probe=true"
    )
fi

exec "$script_dir/run_white_lion_ansible.sh" "${ansible_arguments[@]}"
