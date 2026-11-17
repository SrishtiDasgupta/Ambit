#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/process_lifecycle"
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_trusted_successful_exec_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL contains an unsafe character" >&2
        exit 2
        ;;
esac
destination="$project_root/build/trusted-successful-exec-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "trusted successful-exec preparation requires Linux" >&2
    exit 1
fi
for command_name in clang cc file find pkg-config sha256sum sort xargs mktemp; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "required command is unavailable: $command_name" >&2
        exit 1
    fi
done
if [ ! -f "$vmlinux_header" ] || [ -L "$vmlinux_header" ]; then
    echo "AMBIT_VMLINUX_H must be a regular non-symlink file" >&2
    exit 1
fi
if [ -e "$destination" ]; then
    echo "refusing to replace existing build: $destination" >&2
    exit 1
fi
pkg-config --exists libbpf

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.trusted-successful-exec.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary/vmlinux.h"

bpf_object="$temporary/trusted_successful_exec_v01.bpf.o"
collector="$temporary/ambit-trusted-successful-exec-v01"
source_manifest="$temporary/runtime-source-SHA256SUMS"
provenance="$temporary/build-provenance.txt"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    "-fdebug-prefix-map=$temporary=/build/ambit-trusted-successful-exec" \
    "-fdebug-prefix-map=$project_root=/src/ambit" \
    -I "$temporary" -I "$source_directory" \
    -c "$source_directory/successful_exec_identity_v01.bpf.c" \
    -o "$bpf_object"

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# libbpf's pkg-config value is intentionally a compiler/linker argument list.
# shellcheck disable=SC2086
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
    -I "$source_directory" \
    "$source_directory/successful_exec_collector_v01.c" \
    "$source_directory/bpf_load_v01.c" \
    "$source_directory/json_writer_v01.c" \
    -o "$collector" $libbpf_flags

file "$bpf_object" | grep -F "eBPF" >/dev/null
file "$collector" | grep -F "ELF 64-bit" >/dev/null

(
    cd "$project_root"
    sha256sum \
        src/ambit/sensors/collector_record_output_v01.h \
        src/ambit/sensors/process_lifecycle/abi_v01.h \
        src/ambit/sensors/process_lifecycle/bpf_load_v01.c \
        src/ambit/sensors/process_lifecycle/bpf_load_v01.h \
        src/ambit/sensors/process_lifecycle/json_writer_v01.c \
        src/ambit/sensors/process_lifecycle/json_writer_v01.h \
        src/ambit/sensors/process_lifecycle/successful_exec_abi_v01.h \
        src/ambit/sensors/process_lifecycle/successful_exec_collector_v01.c \
        src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c
) >"$source_manifest"

{
    echo "schema=ambit.trusted-successful-exec-build/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    echo "runtime_source_manifest_sha256=$(sha256sum "$source_manifest" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$bpf_object" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | sed -n '1p')"
    echo "cc_version=$(cc --version | sed -n '1p')"
} >"$provenance"

rm "$temporary/vmlinux.h"
chmod 0555 "$collector"
chmod 0444 "$bpf_object" "$source_manifest" "$provenance"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM

echo "prepared=$destination"
sha256sum "$destination"/*
