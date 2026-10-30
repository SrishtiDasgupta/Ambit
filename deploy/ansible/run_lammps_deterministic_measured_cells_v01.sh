#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_deterministic_measured_cells_v01.sh QUALIFICATION_ID CONTROLLER_PROFILE" >&2
    exit 2
fi

qualification_id="$1"
controller_profile="$2"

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

"$script_dir/run_lammps_deterministic_controller_qualification_v01.sh" \
    "$qualification_id" "$controller_profile" \
    >"$controller_log" 2>&1 || controller_status="$?"
controller_status="${controller_status:-0}"
if [[ "$controller_status" -ne 0 ]]; then
    echo "deterministic controller failed; log retained at $controller_log" >&2
    exit "$controller_status"
fi

echo "controller_log=$controller_log"
echo "verification=pass"
