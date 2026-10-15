#!/usr/bin/env bash

set -euo pipefail
umask 077

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIRECTORY")"
PRODUCTION_SOURCE_DIRECTORY="$PROJECT_ROOT/src/ambit/production_gate"
FROZEN_SUPPORT_DIRECTORY="$PROJECT_ROOT/src/ambit/pilot_gate"
if [[ "$#" -gt 1 ]]; then
    echo "usage: prepare_production_gate_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
BUILD_LABEL="${1:-v01}"
if [[ -z "$BUILD_LABEL" || "$BUILD_LABEL" =~ [^A-Za-z0-9._-] ]]; then
    echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
    exit 2
fi
STAGING_DIRECTORY="$PROJECT_ROOT/build/production-gate-$BUILD_LABEL"

PRODUCTION_SOURCES=(
    "$PRODUCTION_SOURCE_DIRECTORY/gate_main_v01.c"
    "$PRODUCTION_SOURCE_DIRECTORY/gate_json_v01.c"
)
PRODUCTION_HEADERS=(
    "$PRODUCTION_SOURCE_DIRECTORY/gate_json_v01.h"
)
# These files supply Linux identity, atomic write-once storage, and bounded waiting
# only. The production protocol and JSON are implemented exclusively above.
FROZEN_SUPPORT_SOURCES=(
    "$FROZEN_SUPPORT_DIRECTORY/gate_identity_linux_v01.c"
    "$FROZEN_SUPPORT_DIRECTORY/gate_store_v01.c"
    "$FROZEN_SUPPORT_DIRECTORY/gate_wait_v01.c"
)
FROZEN_SUPPORT_HEADERS=(
    "$FROZEN_SUPPORT_DIRECTORY/gate_identity_linux_v01.h"
    "$FROZEN_SUPPORT_DIRECTORY/gate_store_v01.h"
    "$FROZEN_SUPPORT_DIRECTORY/gate_wait_v01.h"
)

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "production gate preparation requires Linux" >&2
    exit 1
fi
for command in cc file pkg-config sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "required command is unavailable: $command" >&2
        exit 1
    fi
done
pkg-config --exists json-c openssl
if [[ -e "$STAGING_DIRECTORY" ]]; then
    echo "refusing to replace existing staging directory: $STAGING_DIRECTORY" >&2
    exit 1
fi
for source in \
    "${PRODUCTION_SOURCES[@]}" \
    "${PRODUCTION_HEADERS[@]}" \
    "${FROZEN_SUPPORT_SOURCES[@]}" \
    "${FROZEN_SUPPORT_HEADERS[@]}"; do
    if [[ ! -f "$source" ]]; then
        echo "required production gate source is unavailable: $source" >&2
        exit 1
    fi
done

mkdir -p "$PROJECT_ROOT/build"
TEMPORARY_DIRECTORY="$(mktemp -d "$PROJECT_ROOT/build/.production-gate-v01.XXXXXX")"
trap 'rm -rf -- "$TEMPORARY_DIRECTORY"' EXIT HUP INT TERM

GATE_EXECUTABLE="$TEMPORARY_DIRECTORY/ambit-production-gate-v01"
PROVENANCE="$TEMPORARY_DIRECTORY/gate-build-provenance.txt"
HELP_OUTPUT="$TEMPORARY_DIRECTORY/help.txt"
read -r -a DEPENDENCY_CFLAGS <<<"$(pkg-config --cflags --static json-c openssl)"
read -r -a DEPENDENCY_LIBS <<<"$(pkg-config --libs --static json-c openssl)"

cc \
    -std=c11 \
    -O2 \
    -Wall \
    -Wextra \
    -Werror \
    -pedantic \
    -D_POSIX_C_SOURCE=200809L \
    -static \
    -I "$PRODUCTION_SOURCE_DIRECTORY" \
    -I "$FROZEN_SUPPORT_DIRECTORY" \
    "${DEPENDENCY_CFLAGS[@]}" \
    "${PRODUCTION_SOURCES[@]}" \
    "${FROZEN_SUPPORT_SOURCES[@]}" \
    -o "$GATE_EXECUTABLE" \
    "${DEPENDENCY_LIBS[@]}"

file "$GATE_EXECUTABLE" | grep -F "statically linked" >/dev/null
"$GATE_EXECUTABLE" --help >"$HELP_OUTPUT"
grep -F -- "--coordination-root ABSOLUTE_PATH" "$HELP_OUTPUT" >/dev/null
grep -F -- "--sif-sha256 64_HEX" "$HELP_OUTPUT" >/dev/null
rm -f "$HELP_OUTPUT"

{
    echo "schema=ambit.production-gate-build-provenance/v0.1"
    echo "build_label=$BUILD_LABEL"
    echo "protocol_schema=ambit.production-workload-barrier/v0.1"
    echo "support_boundary=frozen-linux-identity-store-wait-v01"
    echo "build_command=cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -D_POSIX_C_SOURCE=200809L -static PRODUCTION_SOURCES FROZEN_SUPPORT_SOURCES -o GATE $(pkg-config --libs --static json-c openssl)"
    echo "gate_sha256=$(sha256sum "$GATE_EXECUTABLE" | cut -d ' ' -f 1)"
    echo "gate_file=$(file -b "$GATE_EXECUTABLE")"
    for source in "${PRODUCTION_SOURCES[@]}" "${PRODUCTION_HEADERS[@]}"; do
        echo "source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1) path=${source#"$PROJECT_ROOT/"}"
    done
    for source in "${FROZEN_SUPPORT_SOURCES[@]}" "${FROZEN_SUPPORT_HEADERS[@]}"; do
        echo "support_source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1) path=${source#"$PROJECT_ROOT/"}"
    done
    echo "dependency_versions_begin"
    pkg-config --modversion json-c openssl
    echo "dependency_versions_end"
    echo "dependency_static_libs=$(pkg-config --libs --static json-c openssl)"
    echo "compiler_path=$(command -v cc)"
    echo "compiler_version_begin"
    cc --version
    echo "compiler_version_end"
} >"$PROVENANCE"

chmod 0555 "$GATE_EXECUTABLE"
chmod 0444 "$PROVENANCE"
mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"
trap - EXIT HUP INT TERM

echo "prepared=$STAGING_DIRECTORY"
sha256sum "$STAGING_DIRECTORY/ambit-production-gate-v01" \
    "$STAGING_DIRECTORY/gate-build-provenance.txt"
