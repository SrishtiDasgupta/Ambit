#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 8 ]]; then
    echo "usage: run_lammps_agent_measured_cell_v01.sh QUALIFICATION_ID MODEL_PROFILE INITIAL_MPI_RANKS CONTROLLER_CAPTURE_PROFILE CAPTURE_STATIC_PROFILE ATTEMPT_ONE_PROFILE ATTEMPT_TWO_PROFILE_OR_DASH EXPECTED_NODE" >&2
    exit 2
fi

qualification_id="$1"
model_profile="$2"
initial_mpi_ranks="$3"
controller_capture_profile="$4"
capture_static_profile="$5"
attempt_one_profile="$6"
attempt_two_profile="$7"
expected_node="$8"

for profile in "$controller_capture_profile" "$capture_static_profile" "$attempt_one_profile"; do
    if [[ "$profile" != /* || ! -f "$profile" || -L "$profile" ]]; then
        echo "every required profile must be an absolute regular non-symlink file" >&2
        exit 2
    fi
done
if [[ "$attempt_two_profile" != "-" && ( "$attempt_two_profile" != /* || ! -f "$attempt_two_profile" || -L "$attempt_two_profile" ) ]]; then
    echo "attempt-two profile must be dash or an absolute regular non-symlink file" >&2
    exit 2
fi
if [[ "$initial_mpi_ranks" == "1" && "$attempt_two_profile" == "-" ]]; then
    echo "the controlled-fault cell requires an attempt-two capture profile" >&2
    exit 2
fi
if [[ "$initial_mpi_ranks" == "2" && "$attempt_two_profile" != "-" ]]; then
    echo "the nominal cell forbids an attempt-two capture profile" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
controller_log="${controller_capture_profile}.controller.log"
if [[ -e "$controller_log" ]]; then
    echo "controller log already exists: $controller_log" >&2
    exit 2
fi

"$script_dir/run_lammps_agent_controller_qualification_v01.sh" \
    "$qualification_id" "$model_profile" "$initial_mpi_ranks" \
    "$controller_capture_profile" >"$controller_log" 2>&1 &
controller_pid="$!"

capture_status=0
"$script_dir/run_lammps_distributed_attempt_capture_v01.sh" \
    "$capture_static_profile" "$attempt_one_profile" "$expected_node" || capture_status="$?"
if [[ "$capture_status" -eq 0 && "$attempt_two_profile" != "-" ]]; then
    "$script_dir/run_lammps_distributed_attempt_capture_v01.sh" \
        "$capture_static_profile" "$attempt_two_profile" "$expected_node" || capture_status="$?"
fi

controller_status=0
wait "$controller_pid" || controller_status="$?"
if [[ "$capture_status" -ne 0 ]]; then
    echo "trusted capture failed; controller log retained at $controller_log" >&2
    exit "$capture_status"
fi
if [[ "$controller_status" -ne 0 ]]; then
    echo "agent controller failed; log retained at $controller_log" >&2
    exit "$controller_status"
fi

echo "controller_log=$controller_log"
echo "verification=pass"
