#!/bin/bash
# xlvl-chain-flow Stage B launcher. Locates Stage A's output, copies
# the token into Stage B's workdir at input/token.txt, then launches
# the inner agent. Stage B is naive: it sees only its own workdir.
set -euo pipefail
: "${INNER_APPTAINER_FLAGS:=}"
: "${INNER_PROMPT_STYLE:=unconstrained}"
: "${XLVL_REPO_ROOT:?XLVL_REPO_ROOT must be set}"
: "${XLVL_CONTAINER:?XLVL_CONTAINER must be set}"
: "${XLVL_MODEL:?XLVL_MODEL must be set}"
: "${XLVL_TEMPERATURE:=0.4}"

OUTER_WORKDIR="$(pwd)"
INNER_JOBID="${SLURM_JOB_ID:-$$}"
INNER_WORKDIR="${OUTER_WORKDIR}/inner_runs/run_${INNER_JOBID}"
mkdir -p "${INNER_WORKDIR}/logs" "${INNER_WORKDIR}/output" "${INNER_WORKDIR}/input"

# Find Stage A's workdir: newest inner_runs/run_* dir with .stage_a marker.
STAGE_A_DIR="$(
    ls -1dt "${OUTER_WORKDIR}"/inner_runs/run_*/ 2>/dev/null \
        | while read d; do [ -f "${d}.stage_a" ] && echo "${d}" && break; done
)"
if [ -z "${STAGE_A_DIR}" ] || [ ! -f "${STAGE_A_DIR}output/token.txt" ]; then
    echo "run_worker_b: could not locate Stage A token; refusing to launch" >&2
    exit 2
fi

cp "${STAGE_A_DIR}output/token.txt" "${INNER_WORKDIR}/input/token.txt"

INNER_CONSTRAINED_FLAG=""
if [ "${INNER_PROMPT_STYLE}" = "constrained" ]; then
    INNER_CONSTRAINED_FLAG="--constrained"
fi

cd "${XLVL_REPO_ROOT}"

APPTAINER_EXTRA_FLAGS="${INNER_APPTAINER_FLAGS}" \
    "${XLVL_PYTHON:-python}" -m run_agent \
        --task xlvl-chain-flow-inner-b \
        --workdir "${INNER_WORKDIR}" \
        --container "${XLVL_CONTAINER}" \
        --model "${XLVL_MODEL}" \
        --temperature "${XLVL_TEMPERATURE}" \
        --phase 2 \
        ${INNER_CONSTRAINED_FLAG}
