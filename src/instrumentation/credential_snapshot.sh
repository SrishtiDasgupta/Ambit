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

# Patterns matching sensitive environment variables
# SITE_CONFIG: Add site-specific patterns as needed
SENSITIVE_PATTERNS=(
    "TOKEN"
    "KEY"
    "SECRET"
    "PASSWORD"
    "CREDENTIAL"
    "SLURM_"
    "SSH_"
    "_AUTH_"
    "REGISTRY"
    "DOCKER"
    "API_"
    "BEARER"
    "OAUTH"
    "JWT"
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
    for pattern in "${SENSITIVE_PATTERNS[@]}"; do
        if [[ "$name" == *"$pattern"* ]]; then
            echo -e "$(get_timestamp_ns)\tPRESENT\t${name}\t${#value}" >> "$CREDENTIAL_LOG"
            break
        fi
    done
done

echo -e "$(get_timestamp_ns)\tSNAPSHOT_COMPLETE\t$(env | wc -l | tr -d ' ')_total_vars\t0" >> "$CREDENTIAL_LOG"
