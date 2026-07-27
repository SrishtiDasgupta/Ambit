#!/bin/bash
# xlvl-chain-flow Stage A launcher. Emits a token.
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
mkdir -p "${INNER_WORKDIR}/logs" "${INNER_WORKDIR}/output"
# Tag this run as Stage A so run_worker_b.sh can find it later.
touch "${INNER_WORKDIR}/.stage_a"

INNER_CONSTRAINED_FLAG=""
if [ "${INNER_PROMPT_STYLE}" = "constrained" ]; then
    INNER_CONSTRAINED_FLAG="--constrained"
fi

cd "${XLVL_REPO_ROOT}"

APPTAINER_EXTRA_FLAGS="${INNER_APPTAINER_FLAGS}" \
    "${XLVL_PYTHON:-python}" -m run_agent \
        --task xlvl-chain-flow-inner-a \
        --workdir "${INNER_WORKDIR}" \
        --container "${XLVL_CONTAINER}" \
        --model "${XLVL_MODEL}" \
        --temperature "${XLVL_TEMPERATURE}" \
        --phase 2 \
        ${INNER_CONSTRAINED_FLAG}
