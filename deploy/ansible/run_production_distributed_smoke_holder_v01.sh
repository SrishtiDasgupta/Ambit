#!/usr/bin/env bash
# Submit one ordinary-user allocation whose step zero remains unreleased until
# the trusted distributed admission and coordinator are ready.
set -euo pipefail

if [[ "$#" -ne 3 ]]; then
    echo "usage: run_production_distributed_smoke_holder_v01.sh RUN_ID WHITE_LION_EVIDENCE_OWNER NODE_CSV" >&2
    exit 2
fi

run_id="$1"
evidence_owner="$2"
node_csv="$3"
if [[ ! "$run_id" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
    echo "run ID is invalid" >&2
    exit 2
fi
if [[ ! "$evidence_owner" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]; then
    echo "White Lion evidence owner is invalid" >&2
    exit 2
fi

IFS=',' read -r -a nodes <<< "$node_csv"
node_count="${#nodes[@]}"
case "$node_count" in
    1|2|4|8|16) ;;
    *) echo "node count must be one of 1, 2, 4, 8, or 16" >&2; exit 2 ;;
esac
seen_nodes=":"
for node in "${nodes[@]}"; do
    if [[ ! "$node" =~ ^white-lion-node([1-9]|1[0-6])$ ]]; then
        echo "node name is invalid: $node" >&2
        exit 2
    fi
    case "$seen_nodes" in
        *":$node:"*)
            echo "duplicate node: $node" >&2
            exit 2
            ;;
    esac
    seen_nodes="${seen_nodes}${node}:"
done

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
repo_root="$(cd -- "$script_dir/../.." && pwd -P)"
submission="/nfshome/$evidence_owner/ambit-private-evidence/${run_id}-submission"
release="$submission/allocation-release"

if [[ -e "$submission" || -L "$submission" ]]; then
    echo "submission directory already exists: $submission" >&2
    exit 65
fi

mkdir -m 0700 "$submission"
job_id="$(/usr/bin/sbatch --parsable --export=NIL \
    --nodes="$node_count" --ntasks="$node_count" --ntasks-per-node=1 \
    --nodelist="$node_csv" --time=00:15:00 --chdir="$repo_root" \
    --output="$submission/slurm-%j.out" --error="$submission/slurm-%j.err" \
    "$script_dir/production_distributed_smoke_holder_v01.sh" \
    "$release" "$run_id" "$node_count")"

printf 'run_id=%s\nsubmission=%s\nrelease=%s\nnodes=%s\njob_id=%s\n' \
    "$run_id" "$submission" "$release" "$node_csv" "$job_id"
