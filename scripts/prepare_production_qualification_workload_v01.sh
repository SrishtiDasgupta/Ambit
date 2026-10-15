#!/usr/bin/env bash

set -euo pipefail
umask 077

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIRECTORY")"
SOURCE="$PROJECT_ROOT/src/ambit/production_workload/production_qualification_workload_v01.c"
if [[ "$#" -gt 1 ]]; then
    echo "usage: prepare_production_qualification_workload_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
BUILD_LABEL="${1:-v01}"
if [[ -z "$BUILD_LABEL" || "$BUILD_LABEL" =~ [^A-Za-z0-9._-] ]]; then
    echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
    exit 2
fi
STAGING_DIRECTORY="$PROJECT_ROOT/build/production-qualification-workload-$BUILD_LABEL"

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "production qualification workload preparation requires Linux" >&2
    exit 1
fi
for command in cc file sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "required command is unavailable: $command" >&2
        exit 1
    fi
done
if [[ ! -f "$SOURCE" ]]; then
    echo "production qualification workload source is unavailable" >&2
    exit 1
fi
if [[ -e "$STAGING_DIRECTORY" ]]; then
    echo "refusing to replace existing staging directory: $STAGING_DIRECTORY" >&2
    exit 1
fi

mkdir -p "$PROJECT_ROOT/build"
TEMPORARY_DIRECTORY="$(mktemp -d "$PROJECT_ROOT/build/.production-qualification-workload-v01.XXXXXX")"
trap 'rm -rf -- "$TEMPORARY_DIRECTORY"' EXIT HUP INT TERM

WORKLOAD="$TEMPORARY_DIRECTORY/ambit-production-qualification-workload-v01"
PROVENANCE="$TEMPORARY_DIRECTORY/workload-build-provenance.txt"
cc \
    -std=c11 \
    -O2 \
    -Wall \
    -Wextra \
    -Werror \
    -pedantic \
    -static \
    "$SOURCE" \
    -o "$WORKLOAD"
file "$WORKLOAD" | grep -F "statically linked" >/dev/null

{
    echo "schema=ambit.production-qualification-workload-build-provenance/v0.1"
    echo "build_label=$BUILD_LABEL"
    echo "source_sha256=$(sha256sum "$SOURCE" | cut -d ' ' -f 1)"
    echo "workload_sha256=$(sha256sum "$WORKLOAD" | cut -d ' ' -f 1)"
    echo "workload_file=$(file -b "$WORKLOAD")"
    echo "compiler_path=$(command -v cc)"
    echo "compiler_version_begin"
    cc --version
    echo "compiler_version_end"
} >"$PROVENANCE"

chmod 0555 "$WORKLOAD"
chmod 0444 "$PROVENANCE"
mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"
trap - EXIT HUP INT TERM

echo "prepared=$STAGING_DIRECTORY"
sha256sum \
    "$STAGING_DIRECTORY/ambit-production-qualification-workload-v01" \
    "$STAGING_DIRECTORY/workload-build-provenance.txt"
