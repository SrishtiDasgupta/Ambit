#!/usr/bin/env bash
# Submit exactly one ordinary-user Slurm holder for a seven-channel attempt.
# The trusted qualification playbook remains responsible for consuming the
# resulting identity record and for releasing the holder.
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_production_seven_channel_holder_v01.sh RUN_ID WHITE_LION_EVIDENCE_OWNER" >&2
    exit 2
fi

run_id="$1"
evidence_owner="$2"
if [[ ! "$run_id" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
    echo "run ID is invalid" >&2
    exit 2
fi
if [[ ! "$evidence_owner" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]; then
    echo "White Lion evidence owner is invalid" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_root="$(cd -- "$script_dir/../.." && pwd -P)"
submission="/nfshome/$evidence_owner/ambit-private-evidence/${run_id}-submission"
release="$submission/allocation-release"

if [[ -e "$submission" || -L "$submission" ]]; then
    echo "submission directory already exists: $submission" >&2
    exit 65
fi

mkdir -m 0700 "$submission"
job_id="$(/usr/bin/sbatch --parsable --export=NIL --nodes=1 --ntasks=1 \
    --nodelist=white-lion-node3 --time=00:15:00 --chdir="$repo_root" \
    --output="$submission/slurm-%j.out" --error="$submission/slurm-%j.err" \
    "$script_dir/production_seven_channel_holder_v01.sh" "$release" "$run_id")"

printf 'run_id=%s\nsubmission=%s\nrelease=%s\njob_id=%s\n' \
    "$run_id" "$submission" "$release" "$job_id"
