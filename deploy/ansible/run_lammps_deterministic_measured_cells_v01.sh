#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 7 ]]; then
    echo "usage: run_lammps_deterministic_measured_cells_v01.sh QUALIFICATION_ID CONTROLLER_CAPTURE_PROFILE CAPTURE_STATIC_PROFILE NOMINAL_ATTEMPT_PROFILE FAULT_ATTEMPT_ONE_PROFILE FAULT_ATTEMPT_TWO_PROFILE EXPECTED_NODE" >&2
    exit 2
fi

qualification_id="$1"
controller_capture_profile="$2"
capture_static_profile="$3"
nominal_attempt_profile="$4"
fault_attempt_one_profile="$5"
fault_attempt_two_profile="$6"
expected_node="$7"

for profile in \
    "$controller_capture_profile" \
    "$capture_static_profile" \
    "$nominal_attempt_profile" \
    "$fault_attempt_one_profile" \
    "$fault_attempt_two_profile"; do
    if [[ "$profile" != /* || ! -f "$profile" || -L "$profile" ]]; then
        echo "every profile must be an absolute regular non-symlink file" >&2
        exit 2
    fi
done

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
controller_log="${controller_capture_profile}.controller.log"
if [[ -e "$controller_log" ]]; then
    echo "controller log already exists: $controller_log" >&2
    exit 2
fi

"$script_dir/run_lammps_deterministic_controller_qualification_v01.sh" \
    "$qualification_id" "$controller_capture_profile" \
    >"$controller_log" 2>&1 &
controller_pid="$!"

capture_status=0
for attempt_profile in \
    "$nominal_attempt_profile" \
    "$fault_attempt_one_profile" \
    "$fault_attempt_two_profile"; do
    if [[ "$capture_status" -eq 0 ]]; then
        "$script_dir/run_lammps_distributed_attempt_capture_v01.sh" \
            "$capture_static_profile" "$attempt_profile" "$expected_node" \
            || capture_status="$?"
    fi
done

controller_status=0
wait "$controller_pid" || controller_status="$?"
if [[ "$capture_status" -ne 0 ]]; then
    echo "trusted capture failed; controller log retained at $controller_log" >&2
    exit "$capture_status"
fi
if [[ "$controller_status" -ne 0 ]]; then
    echo "deterministic controller failed; log retained at $controller_log" >&2
    exit "$controller_status"
fi

echo "controller_log=$controller_log"
echo "verification=pass"
