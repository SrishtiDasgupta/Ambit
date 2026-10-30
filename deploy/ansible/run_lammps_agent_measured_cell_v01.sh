#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 4 ]]; then
    echo "usage: run_lammps_agent_measured_cell_v01.sh QUALIFICATION_ID MODEL_PROFILE INITIAL_MPI_RANKS CONTROLLER_PROFILE" >&2
    exit 2
fi

qualification_id="$1"
model_profile="$2"
initial_mpi_ranks="$3"
controller_profile="$4"

if [[ "$controller_profile" != /* || ! -f "$controller_profile" || -L "$controller_profile" ]]; then
    echo "controller profile must be an absolute regular non-symlink file" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
controller_log="${controller_profile}.controller.log"
if [[ -e "$controller_log" ]]; then
    echo "controller log already exists: $controller_log" >&2
    exit 2
fi

"$script_dir/run_lammps_agent_controller_qualification_v01.sh" \
    "$qualification_id" "$model_profile" "$initial_mpi_ranks" \
    "$controller_profile" >"$controller_log" 2>&1 || controller_status="$?"
controller_status="${controller_status:-0}"
if [[ "$controller_status" -ne 0 ]]; then
    echo "agent controller failed; log retained at $controller_log" >&2
    exit "$controller_status"
fi

echo "controller_log=$controller_log"
echo "verification=pass"
