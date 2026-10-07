#!/usr/bin/env bash

set -euo pipefail
umask 077

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIRECTORY")"
WITNESS_SOURCE_DIRECTORY="$PROJECT_ROOT/src/ambit/pilot_apptainer_witness"
GATE_SOURCE_DIRECTORY="$PROJECT_ROOT/src/ambit/pilot_gate"
STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-apptainer-witness-v01"

SOURCES=(
    "$WITNESS_SOURCE_DIRECTORY/witness_main_v01.c"
    "$WITNESS_SOURCE_DIRECTORY/witness_json_v01.c"
    "$GATE_SOURCE_DIRECTORY/gate_store_v01.c"
    "$GATE_SOURCE_DIRECTORY/gate_wait_v01.c"
)
HEADERS=(
    "$WITNESS_SOURCE_DIRECTORY/witness_json_v01.h"
    "$GATE_SOURCE_DIRECTORY/gate_store_v01.h"
    "$GATE_SOURCE_DIRECTORY/gate_wait_v01.h"
)

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "Apptainer witness preparation requires Linux" >&2
    exit 1
fi

for command in cc file pkg-config sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "required command is unavailable: $command" >&2
        exit 1
    fi
done

pkg-config --exists json-c
if [[ -e "$STAGING_DIRECTORY" ]]; then
    echo "refusing to replace existing staging directory: $STAGING_DIRECTORY" >&2
    exit 1
fi
for source in "${SOURCES[@]}" "${HEADERS[@]}"; do
    if [[ ! -f "$source" ]]; then
        echo "required witness source is unavailable: $source" >&2
        exit 1
    fi
done

mkdir -p "$PROJECT_ROOT/build"
TEMPORARY_DIRECTORY="$(mktemp -d "$PROJECT_ROOT/build/.pilot-apptainer-witness-v01.XXXXXX")"
trap 'rm -rf -- "$TEMPORARY_DIRECTORY"' EXIT HUP INT TERM

WITNESS_EXECUTABLE="$TEMPORARY_DIRECTORY/ambit-container-witness-v01"
PROVENANCE="$TEMPORARY_DIRECTORY/witness-build-provenance.txt"
HELP_OUTPUT="$TEMPORARY_DIRECTORY/help.txt"
read -r -a DEPENDENCY_CFLAGS <<<"$(pkg-config --cflags --static json-c)"
read -r -a DEPENDENCY_LIBS <<<"$(pkg-config --libs --static json-c)"

cc \
    -std=c11 \
    -O2 \
    -Wall \
    -Wextra \
    -Werror \
    -pedantic \
    -D_POSIX_C_SOURCE=200809L \
    -static \
    -I "$WITNESS_SOURCE_DIRECTORY" \
    -I "$GATE_SOURCE_DIRECTORY" \
    "${DEPENDENCY_CFLAGS[@]}" \
    "${SOURCES[@]}" \
    -o "$WITNESS_EXECUTABLE" \
    "${DEPENDENCY_LIBS[@]}"

file "$WITNESS_EXECUTABLE" | grep -F "statically linked" >/dev/null
"$WITNESS_EXECUTABLE" --help >"$HELP_OUTPUT"
grep -F -- "--invocation-ordinal POSITIVE_INTEGER" "$HELP_OUTPUT" >/dev/null
rm -f "$HELP_OUTPUT"

{
    echo "schema=ambit.pilot-apptainer-witness-build-provenance/v0.1"
    echo "build_command=cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -D_POSIX_C_SOURCE=200809L -static SOURCES -o WITNESS $(pkg-config --libs --static json-c)"
    echo "witness_sha256=$(sha256sum "$WITNESS_EXECUTABLE" | cut -d ' ' -f 1)"
    echo "witness_file=$(file -b "$WITNESS_EXECUTABLE")"
    for source in "${SOURCES[@]}" "${HEADERS[@]}"; do
        echo "source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1) path=${source#"$PROJECT_ROOT/"}"
    done
    echo "dependency_versions_begin"
    pkg-config --modversion json-c
    echo "dependency_versions_end"
    echo "dependency_static_libs=$(pkg-config --libs --static json-c)"
    echo "compiler_path=$(command -v cc)"
    echo "compiler_version_begin"
    cc --version
    echo "compiler_version_end"
} >"$PROVENANCE"

chmod 0555 "$WITNESS_EXECUTABLE"
chmod 0444 "$PROVENANCE"
mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"
trap - EXIT HUP INT TERM

echo "prepared=$STAGING_DIRECTORY"
sha256sum "$STAGING_DIRECTORY/ambit-container-witness-v01" \
    "$STAGING_DIRECTORY/witness-build-provenance.txt"
