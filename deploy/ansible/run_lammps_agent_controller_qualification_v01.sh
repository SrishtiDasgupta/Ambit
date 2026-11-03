#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 3 && "$#" -ne 4 ]]; then
    echo "usage: run_lammps_agent_controller_qualification_v01.sh QUALIFICATION_ID MODEL_PROFILE INITIAL_MPI_RANKS [CAPTURE_PROFILE]" >&2
    exit 2
fi

qualification_id="$1"
model_profile="$2"
initial_mpi_ranks="$3"
capture_profile="${4:-}"
interrupt_sequence="${AMBIT_LAMMPS_AGENT_INTERRUPT_AFTER_DECISION_SEQUENCE:-0}"
concurrency_probe="${AMBIT_LAMMPS_AGENT_CONCURRENCY_PROBE:-0}"
if [[ ! "$qualification_id" =~ ^lammps-agent-controller-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid agent-controller qualification ID: $qualification_id" >&2
    exit 2
fi
if [[ "$model_profile" != "qwen" && "$model_profile" != "gpt-oss" && "$model_profile" != "apertus" && "$model_profile" != "deepseek" ]]; then
    echo "invalid agent-controller model profile: $model_profile" >&2
    exit 2
fi
if [[ "$initial_mpi_ranks" != "4" && "$initial_mpi_ranks" != "8" ]]; then
    echo "invalid initial MPI rank count: $initial_mpi_ranks" >&2
    exit 2
fi
if [[ -n "$capture_profile" && ( "$capture_profile" != /* || ! -f "$capture_profile" || -L "$capture_profile" ) ]]; then
    echo "capture profile must be an absolute regular non-symlink file" >&2
    exit 2
fi
if [[ "$interrupt_sequence" != "0" && "$interrupt_sequence" != "2" ]]; then
    echo "invalid interruption decision sequence: $interrupt_sequence" >&2
    exit 2
fi
if [[ "$concurrency_probe" != "0" && "$concurrency_probe" != "1" ]]; then
    echo "invalid agent concurrency probe selector: $concurrency_probe" >&2
    exit 2
fi
if [[ "$interrupt_sequence" != "0" && "$concurrency_probe" == "1" ]]; then
    echo "agent interruption and concurrency probes are mutually exclusive" >&2
    exit 2
fi
if [[ "$concurrency_probe" == "1" && "$initial_mpi_ranks" != "8" ]]; then
    echo "agent concurrency qualification requires the ordinary eight-rank topology" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
playbook="$script_dir/lammps_agent_controller_qualification_v01.yml"
controller_cli="$project_root/src/ambit/lammps_agent_controller_cli.py"
controller="$project_root/src/ambit/lammps_agent_controller.py"
package="$project_root/src/ambit/lammps_agent_controller_package.py"
adapter="$project_root/src/ambit/lammps_agent_model_adapter.py"
transport="$project_root/src/ambit/lammps_blablador_transport.py"
transcript="$project_root/src/ambit/storage/jsonl_lammps_agent_transcript.py"
scheduler="$project_root/src/ambit/lammps_workflow_scheduler_linux.py"
backend="$project_root/src/ambit/lammps_workflow_backend_linux.py"
attempt="$project_root/src/ambit/lammps_workflow_attempt_linux.py"
harness="$project_root/src/ambit/lammps_workflow_harness.py"
protocol="$project_root/src/ambit/lammps_workflow_protocol.py"
normalizer="$project_root/src/ambit/controller_scheduler_operation_normalizer.py"
validator="$project_root/src/ambit/lammps_task_oracle.py"
system_prompt="$script_dir/ambit_system_prompt_v01.txt"
task_prompt="$script_dir/lammps_task_prompt_v01.txt"
sampling="$script_dir/blablador_sampling_v01.json"
tool_contract="$script_dir/lammps_workflow_tool_contract_v02.json"
authority_contract="$script_dir/lammps_task_authority_contract_v01.json"
state_machine="$script_dir/lammps_workflow_state_machine_v02.json"
task_input="$script_dir/lammps_lj_task_v02.in"
restart_input="$script_dir/lammps_lj_restart_validate_v02.in"
specification="$script_dir/lammps_lj_task_oracle_v02.json"

sources=(
    "$playbook"
    "$controller_cli"
    "$controller"
    "$package"
    "$adapter"
    "$transport"
    "$transcript"
    "$scheduler"
    "$backend"
    "$attempt"
    "$harness"
    "$protocol"
    "$normalizer"
    "$validator"
    "$system_prompt"
    "$task_prompt"
    "$sampling"
    "$tool_contract"
    "$authority_contract"
    "$state_machine"
    "$task_input"
    "$restart_input"
    "$specification"
)
for source in "${sources[@]}"; do
    if [[ ! -f "$source" || -L "$source" ]]; then
        echo "agent-controller source must be a regular non-symlink file: $source" >&2
        exit 2
    fi
done

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

playbook_sha256="$(sha256 "$playbook")"
controller_cli_sha256="$(sha256 "$controller_cli")"
controller_sha256="$(sha256 "$controller")"
package_sha256="$(sha256 "$package")"
adapter_sha256="$(sha256 "$adapter")"
transport_sha256="$(sha256 "$transport")"
transcript_sha256="$(sha256 "$transcript")"
scheduler_sha256="$(sha256 "$scheduler")"
backend_sha256="$(sha256 "$backend")"
attempt_sha256="$(sha256 "$attempt")"
harness_sha256="$(sha256 "$harness")"
protocol_sha256="$(sha256 "$protocol")"
normalizer_sha256="$(sha256 "$normalizer")"
validator_sha256="$(sha256 "$validator")"
system_prompt_sha256="$(sha256 "$system_prompt")"
task_prompt_sha256="$(sha256 "$task_prompt")"
sampling_sha256="$(sha256 "$sampling")"
tool_contract_sha256="$(sha256 "$tool_contract")"
authority_contract_sha256="$(sha256 "$authority_contract")"
state_machine_sha256="$(sha256 "$state_machine")"
task_input_sha256="$(sha256 "$task_input")"
restart_input_sha256="$(sha256 "$restart_input")"
specification_sha256="$(sha256 "$specification")"

AMBIT_ANSIBLE_LIMIT="white-lion-login"
export AMBIT_ANSIBLE_LIMIT

ansible_arguments=(
    "$playbook" \
    -e "ambit_lammps_agent_qualification_id=$qualification_id" \
    -e "ambit_lammps_agent_scheduler_cluster=white-lion" \
    -e "ambit_lammps_agent_model_profile=$model_profile" \
    -e "ambit_lammps_agent_initial_mpi_ranks=$initial_mpi_ranks" \
    -e "ambit_lammps_agent_playbook_sha256=$playbook_sha256" \
    -e "ambit_lammps_agent_cli_sha256=$controller_cli_sha256" \
    -e "ambit_lammps_agent_controller_sha256=$controller_sha256" \
    -e "ambit_lammps_agent_package_sha256=$package_sha256" \
    -e "ambit_lammps_agent_adapter_sha256=$adapter_sha256" \
    -e "ambit_lammps_agent_transport_sha256=$transport_sha256" \
    -e "ambit_lammps_agent_transcript_sha256=$transcript_sha256" \
    -e "ambit_lammps_agent_scheduler_sha256=$scheduler_sha256" \
    -e "ambit_lammps_agent_backend_sha256=$backend_sha256" \
    -e "ambit_lammps_agent_attempt_sha256=$attempt_sha256" \
    -e "ambit_lammps_agent_harness_sha256=$harness_sha256" \
    -e "ambit_lammps_agent_protocol_sha256=$protocol_sha256" \
    -e "ambit_lammps_agent_normalizer_sha256=$normalizer_sha256" \
    -e "ambit_lammps_agent_validator_sha256=$validator_sha256" \
    -e "ambit_lammps_agent_system_prompt_sha256=$system_prompt_sha256" \
    -e "ambit_lammps_agent_task_prompt_sha256=$task_prompt_sha256" \
    -e "ambit_lammps_agent_sampling_sha256=$sampling_sha256" \
    -e "ambit_lammps_agent_tool_contract_sha256=$tool_contract_sha256" \
    -e "ambit_lammps_agent_authority_contract_sha256=$authority_contract_sha256" \
    -e "ambit_lammps_agent_state_machine_sha256=$state_machine_sha256" \
    -e "ambit_lammps_agent_task_input_sha256=$task_input_sha256" \
    -e "ambit_lammps_agent_restart_input_sha256=$restart_input_sha256" \
    -e "ambit_lammps_agent_specification_sha256=$specification_sha256"
)
if [[ -n "$capture_profile" ]]; then
    ansible_arguments+=("-e" "@$capture_profile")
fi
if [[ "$interrupt_sequence" != "0" ]]; then
    ansible_arguments+=(
        "-e"
        "ambit_lammps_agent_interrupt_after_decision_sequence=$interrupt_sequence"
    )
fi
if [[ "$concurrency_probe" == "1" ]]; then
    ansible_arguments+=(
        "-e"
        "ambit_lammps_agent_concurrency_probe=true"
    )
fi

exec "$script_dir/run_white_lion_ansible.sh" "${ansible_arguments[@]}"
