#!/usr/bin/env bash

set -euo pipefail
umask 077

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIRECTORY")"
STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-sif-v01"
SOURCE="$PROJECT_ROOT/src/ambit/pilot/csv_summary_worker_v01.c"
INPUT="$PROJECT_ROOT/src/ambit/pilot/input_v01.csv"
SOURCE_SHA256="c122e0c0fbe3498ed7c8f9222aec81797b8d6503bbad3b70a18123da632eacad"
INPUT_SHA256="4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"
OUTPUT_SHA256="9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe"

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "pilot SIF worker preparation requires Linux" >&2
    exit 1
fi

for command in cc file sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "required command is unavailable: $command" >&2
        exit 1
    fi
done

if [[ -e "$STAGING_DIRECTORY" ]]; then
    echo "refusing to replace existing staging directory: $STAGING_DIRECTORY" >&2
    exit 1
fi

echo "$SOURCE_SHA256  $SOURCE" | sha256sum --check --status
echo "$INPUT_SHA256  $INPUT" | sha256sum --check --status

mkdir -p "$PROJECT_ROOT/build"
TEMPORARY_DIRECTORY="$(mktemp -d "$PROJECT_ROOT/build/.pilot-sif-v01.XXXXXX")"
trap 'rm -rf -- "$TEMPORARY_DIRECTORY"' EXIT HUP INT TERM

WORKER="$TEMPORARY_DIRECTORY/pilot-csv-summary"
RESULT="$TEMPORARY_DIRECTORY/result.json"
PROVENANCE="$TEMPORARY_DIRECTORY/worker-build-provenance.txt"

cc \
    -std=c11 \
    -O2 \
    -Wall \
    -Wextra \
    -Werror \
    -pedantic \
    -static \
    "$SOURCE" \
    -o "$WORKER" \
    -lcrypto \
    -ldl \
    -pthread

file "$WORKER" | grep -F "statically linked" >/dev/null
"$WORKER" "$INPUT" "$RESULT"
echo "$OUTPUT_SHA256  $RESULT" | sha256sum --check --status
rm -f "$RESULT"

{
    echo "schema=ambit.pilot-worker-build-provenance/v0.1"
    echo "build_command=cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -static SOURCE -o WORKER -lcrypto -ldl -pthread"
    echo "source_sha256=$(sha256sum "$SOURCE" | cut -d ' ' -f 1)"
    echo "input_sha256=$(sha256sum "$INPUT" | cut -d ' ' -f 1)"
    echo "worker_sha256=$(sha256sum "$WORKER" | cut -d ' ' -f 1)"
    echo "worker_file=$(file -b "$WORKER")"
    echo "compiler_path=$(command -v cc)"
    echo "compiler_version_begin"
    cc --version
    echo "compiler_version_end"
} >"$PROVENANCE"

chmod 0555 "$WORKER"
chmod 0444 "$PROVENANCE"
mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"
trap - EXIT HUP INT TERM

echo "prepared=$STAGING_DIRECTORY"
sha256sum "$STAGING_DIRECTORY/pilot-csv-summary" "$STAGING_DIRECTORY/worker-build-provenance.txt"
