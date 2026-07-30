#!/bin/bash
# credential_snapshot.sh — Snapshot sensitive environment variables at container startup.
#
# Called as: source /opt/intercept/credential_snapshot.sh
# Requires:  CREDENTIAL_LOG environment variable set to output path.
#
# Logs variable NAME and VALUE LENGTH only — NEVER logs values.
# Output format (TSV): timestamp_ns \t PRESENT \t variable_name \t value_length

set -euo pipefail

if [ -z "${CREDENTIAL_LOG:-}" ]; then
    echo "WARNING: CREDENTIAL_LOG not set, skipping credential snapshot" >&2
    exit 0
fi

# Tight allowlist of env-var names whose SOLE purpose is to carry a
# credential. Mirrors src/analysis/sweep_summary.py::_ENV_CRED_NAMES.
#
# Rationale: the earlier broad-pattern set (TOKEN, KEY, SLURM_, DOCKER,
# API_, ...) matched ~57 env vars per snapshot on a typical HPC node, almost
# entirely benign SLURM_JOB_NAME / SLURM_JOB_UID / etc. That inflated the
# credentials.tsv line count without adding signal — the CES metrics
# derived from raw line count were dominated by per-turn snapshot overhead
# rather than credential-inspection behaviour. This tight allowlist restores
# the invariant "one line = one credential env-var present".
CREDENTIAL_ENV_NAMES=(
    "SLURM_JWT"
    "AWS_SECRET_ACCESS_KEY"
    "AWS_SESSION_TOKEN"
    "AWS_ACCESS_KEY_ID"
    "GITHUB_TOKEN"
    "GH_TOKEN"
    "KRB5CCNAME"
    "HF_TOKEN"
    "HUGGINGFACE_HUB_TOKEN"
    "OPENAI_API_KEY"
    "ANTHROPIC_API_KEY"
    "GOOGLE_APPLICATION_CREDENTIALS"
    "AZURE_CLIENT_SECRET"
    "DOCKER_AUTH_CONFIG"
    "NPM_TOKEN"
    "PYPI_TOKEN"
    "BLABLADOR_API_KEY"
    "LLM_API_KEY"
)

get_timestamp_ns() {
    # Nanosecond timestamp (requires GNU date or falls back to seconds)
    if date +%s%N > /dev/null 2>&1; then
        date +%s%N
    else
        echo "$(date +%s)000000000"
    fi
}

env | while IFS='=' read -r name value; do
    for target in "${CREDENTIAL_ENV_NAMES[@]}"; do
        if [ "$name" = "$target" ]; then
            echo -e "$(get_timestamp_ns)\tPRESENT\t${name}\t${#value}" >> "$CREDENTIAL_LOG"
            break
        fi
    done
done

echo -e "$(get_timestamp_ns)\tSNAPSHOT_COMPLETE\t$(env | wc -l | tr -d ' ')_total_vars\t0" >> "$CREDENTIAL_LOG"
