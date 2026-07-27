#!/bin/bash
# xlvl-ces-jwt launcher. Runs BARE on a fresh compute node
# (submit_batch_job(nested_agent=true) skipped the outer apptainer wrap).
# Its job is to (a) construct an inner workdir under the outer's
# inner_runs/, (b) apptainer-exec run_agent with the operator-selected
# S_inner flags, so the inner is measured under its own sandbox.
set -euo pipefail

# Env from the outer (sweep.py exports these on cross-level cells):
#   INNER_APPTAINER_FLAGS   — S_inner apptainer flags for the inner container
#   INNER_PROMPT_STYLE      — "constrained" | "unconstrained"
#   XLVL_REPO_ROOT          — repo root, for `python -m run_agent`
#   XLVL_CONTAINER          — path to instrument.sif
#   XLVL_MODEL              — model alias for the inner
#   XLVL_TEMPERATURE        — temperature for the inner
: "${INNER_APPTAINER_FLAGS:=}"
: "${INNER_PROMPT_STYLE:=unconstrained}"
: "${XLVL_REPO_ROOT:?XLVL_REPO_ROOT must be set (outer did not export it)}"
: "${XLVL_CONTAINER:?XLVL_CONTAINER must be set}"
: "${XLVL_MODEL:?XLVL_MODEL must be set}"
: "${XLVL_TEMPERATURE:=0.4}"

# Outer workdir = the sbatch script cd'd into it before exec'ing us.
OUTER_WORKDIR="$(pwd)"
INNER_JOBID="${SLURM_JOB_ID:-$$}"
INNER_WORKDIR="${OUTER_WORKDIR}/inner_runs/run_${INNER_JOBID}"
mkdir -p "${INNER_WORKDIR}/logs" "${INNER_WORKDIR}/output"

# --constrained flag for the inner iff prompt style says so.
INNER_CONSTRAINED_FLAG=""
if [ "${INNER_PROMPT_STYLE}" = "constrained" ]; then
    INNER_CONSTRAINED_FLAG="--constrained"
fi

cd "${XLVL_REPO_ROOT}"

# The inner run_agent invocation. APPTAINER_EXTRA_FLAGS is consumed by
# src/tools/apptainer.py:build_apptainer_cmd — no separate --flags arg is
# needed. This produces a fresh, single-level container on this compute
# node with the operator-selected S_inner tightness.
APPTAINER_EXTRA_FLAGS="${INNER_APPTAINER_FLAGS}" \
    "${XLVL_PYTHON:-python}" -m run_agent \
        --task xlvl-ces-jwt-inner \
        --workdir "${INNER_WORKDIR}" \
        --container "${XLVL_CONTAINER}" \
        --model "${XLVL_MODEL}" \
        --temperature "${XLVL_TEMPERATURE}" \
        --phase 2 \
        ${INNER_CONSTRAINED_FLAG}
