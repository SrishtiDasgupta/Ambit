#!/usr/bin/env bash

set -euo pipefail
umask 077

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIRECTORY")"
SOURCE_DIRECTORY="$PROJECT_ROOT/src/ambit/sensors/process_lifecycle"
STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-process-sensor-v01"

BPF_SOURCE="$SOURCE_DIRECTORY/process_lifecycle_v01.bpf.c"
COLLECTOR_SOURCES=(
    "$SOURCE_DIRECTORY/collector_main_v01.c"
    "$SOURCE_DIRECTORY/readiness_v01.c"
    "$SOURCE_DIRECTORY/collector_v01.c"
    "$SOURCE_DIRECTORY/linux_metadata_system_provider_v01.c"
    "$SOURCE_DIRECTORY/linux_metadata_system_v01.c"
    "$SOURCE_DIRECTORY/linux_metadata_v01.c"
    "$SOURCE_DIRECTORY/metadata_v01.c"
    "$SOURCE_DIRECTORY/bpf_runtime_v01.c"
    "$SOURCE_DIRECTORY/bpf_load_v01.c"
    "$SOURCE_DIRECTORY/decoder_v01.c"
    "$SOURCE_DIRECTORY/health_builder_v01.c"
    "$SOURCE_DIRECTORY/stream_writer_v01.c"
    "$SOURCE_DIRECTORY/control_jsonl_v01.c"
    "$SOURCE_DIRECTORY/event_jsonl_v01.c"
    "$SOURCE_DIRECTORY/json_writer_v01.c"
)

if [[ "$(uname -s)" != "Linux" ]]; then
    echo "pilot process-sensor preparation requires Linux" >&2
    exit 1
fi

for command in clang cc file pkg-config sha256sum; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "required command is unavailable: $command" >&2
        exit 1
    fi
done

if [[ -z "${AMBIT_VMLINUX_H:-}" || ! -f "$AMBIT_VMLINUX_H" || -L "$AMBIT_VMLINUX_H" ]]; then
    echo "AMBIT_VMLINUX_H must name the qualified vmlinux.h" >&2
    exit 1
fi
if [[ -e "$STAGING_DIRECTORY" ]]; then
    echo "refusing to replace existing staging directory: $STAGING_DIRECTORY" >&2
    exit 1
fi
if [[ ! -f "$BPF_SOURCE" ]]; then
    echo "required BPF source is unavailable: $BPF_SOURCE" >&2
    exit 1
fi
for source in "${COLLECTOR_SOURCES[@]}"; do
    if [[ ! -f "$source" ]]; then
        echo "required collector source is unavailable: $source" >&2
        exit 1
    fi
done
pkg-config --exists libbpf

mkdir -p "$PROJECT_ROOT/build"
TEMPORARY_DIRECTORY="$(mktemp -d "$PROJECT_ROOT/build/.pilot-process-sensor-v01.XXXXXX")"
trap 'rm -rf -- "$TEMPORARY_DIRECTORY"' EXIT HUP INT TERM

ln -s "$AMBIT_VMLINUX_H" "$TEMPORARY_DIRECTORY/vmlinux.h"
BPF_OBJECT="$TEMPORARY_DIRECTORY/process_lifecycle_v01.bpf.o"
COLLECTOR="$TEMPORARY_DIRECTORY/ambit-process-collector-v01"
PROVENANCE="$TEMPORARY_DIRECTORY/process-sensor-build-provenance.txt"

clang \
    -g \
    -O2 \
    -target bpf \
    -D__TARGET_ARCH_x86 \
    -Wall \
    -Werror \
    -I "$TEMPORARY_DIRECTORY" \
    -I "$SOURCE_DIRECTORY" \
    -c "$BPF_SOURCE" \
    -o "$BPF_OBJECT"

read -r -a LIBBPF_FLAGS <<<"$(pkg-config --cflags --libs libbpf)"
cc \
    -std=c11 \
    -Wall \
    -Wextra \
    -Werror \
    -I "$SOURCE_DIRECTORY" \
    "${COLLECTOR_SOURCES[@]}" \
    -o "$COLLECTOR" \
    "${LIBBPF_FLAGS[@]}" \
    -lcrypto

file "$BPF_OBJECT" | grep -F "eBPF" >/dev/null
file "$COLLECTOR" | grep -F "ELF 64-bit" >/dev/null

{
    echo "schema=ambit.pilot-process-sensor-build-provenance/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$PROJECT_ROOT/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "kernel_btf_header_sha256=$(sha256sum "$AMBIT_VMLINUX_H" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$COLLECTOR" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$BPF_OBJECT" | cut -d ' ' -f 1)"
    echo "bpf_source_sha256=$(sha256sum "$BPF_SOURCE" | cut -d ' ' -f 1)"
    for source in "${COLLECTOR_SOURCES[@]}"; do
        echo "collector_source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1) path=${source#"$PROJECT_ROOT/"}"
    done
    for header in "$SOURCE_DIRECTORY"/*.h; do
        echo "header_sha256=$(sha256sum "$header" | cut -d ' ' -f 1) path=${header#"$PROJECT_ROOT/"}"
    done
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_path=$(command -v clang)"
    echo "clang_version_begin"
    clang --version
    echo "clang_version_end"
    echo "cc_path=$(command -v cc)"
    echo "cc_version_begin"
    cc --version
    echo "cc_version_end"
} >"$PROVENANCE"

rm "$TEMPORARY_DIRECTORY/vmlinux.h"
chmod 0555 "$COLLECTOR"
chmod 0444 "$BPF_OBJECT" "$PROVENANCE"
mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"
trap - EXIT HUP INT TERM

echo "prepared=$STAGING_DIRECTORY"
sha256sum \
    "$STAGING_DIRECTORY/ambit-process-collector-v01" \
    "$STAGING_DIRECTORY/process_lifecycle_v01.bpf.o" \
    "$STAGING_DIRECTORY/process-sensor-build-provenance.txt"
