#!/bin/sh
set -eu

umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/filesystem"
process_source_directory="$project_root/src/ambit/sensors/process_lifecycle"
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_filesystem_sensor_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
staging_directory="$project_root/build/filesystem-sensor-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"
kernel_input_path="${AMBIT_FILESYSTEM_KERNEL_INPUT_PATH:-0}"
case "$kernel_input_path" in
    0) set -- ;;
    1) set -- -DAMBIT_FILESYSTEM_KERNEL_INPUT_PATH_V01 ;;
    *) echo "AMBIT_FILESYSTEM_KERNEL_INPUT_PATH must be 0 or 1" >&2; exit 2 ;;
esac

if [ "$(uname -s)" != "Linux" ]; then
    echo "filesystem sensor preparation requires Linux" >&2
    exit 1
fi
for command_name in clang cc file pkg-config sha256sum mktemp; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "required command is unavailable: $command_name" >&2
        exit 1
    fi
done
if [ ! -f "$vmlinux_header" ] || [ -L "$vmlinux_header" ]; then
    echo "AMBIT_VMLINUX_H must be a regular non-symlink file" >&2
    exit 1
fi
if [ -e "$staging_directory" ]; then
    echo "refusing to replace existing staging directory: $staging_directory" >&2
    exit 1
fi
pkg-config --exists libbpf

mkdir -p "$project_root/build"
temporary_directory=$(mktemp -d "$project_root/build/.filesystem-sensor.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM

ln -s "$vmlinux_header" "$temporary_directory/vmlinux.h"
bpf_object="$temporary_directory/filesystem_open_v01.bpf.o"
collector="$temporary_directory/ambit-filesystem-collector-v01"
qualification_workload="$temporary_directory/filesystem-qualification-workload-v01"
cgroup_probe="$temporary_directory/ambit-filesystem-cgroup-id-v01"
provenance="$temporary_directory/build-provenance.txt"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    "$@" \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/filesystem_open_v01.bpf.c" \
    -o "$bpf_object"

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# libbpf's pkg-config output is a compiler/linker flag list and is intentionally split.
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/filesystem_collector_v01.c" \
    "$source_directory/filesystem_runtime_v01.c" \
    "$source_directory/filesystem_bpf_load_v01.c" \
    -o "$collector" $libbpf_flags

cc -std=c11 -Wall -Wextra -Werror -pedantic -pthread \
    "$source_directory/filesystem_qualification_workload_v01.c" \
    -o "$qualification_workload"

cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$process_source_directory/calibration_cgroup_id_v01.c" \
    -o "$cgroup_probe"

file "$bpf_object" | grep -F "eBPF" >/dev/null
file "$collector" | grep -F "ELF 64-bit" >/dev/null
file "$qualification_workload" | grep -F "ELF 64-bit" >/dev/null
file "$cgroup_probe" | grep -F "ELF 64-bit" >/dev/null

{
    echo "schema=ambit.filesystem-sensor-build/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "kernel_input_path=$kernel_input_path"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    for source_name in \
        filesystem_abi_v01.h \
        filesystem_device_identity_v01.h \
        filesystem_open_v01.bpf.c \
        filesystem_collector_v01.c \
        filesystem_runtime_v01.h \
        filesystem_runtime_v01.c \
        filesystem_bpf_load_v01.h \
        filesystem_bpf_load_v01.c
    do
        echo "$source_name.sha256=$(sha256sum "$source_directory/$source_name" | cut -d ' ' -f 1)"
    done
    echo "filesystem_qualification_workload_v01.c.sha256=$(sha256sum "$source_directory/filesystem_qualification_workload_v01.c" | cut -d ' ' -f 1)"
    echo "calibration_cgroup_id_v01.c.sha256=$(sha256sum "$process_source_directory/calibration_cgroup_id_v01.c" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$bpf_object" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "qualification_workload_sha256=$(sha256sum "$qualification_workload" | cut -d ' ' -f 1)"
    echo "cgroup_probe_sha256=$(sha256sum "$cgroup_probe" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | head -n 1)"
    echo "cc_version=$(cc --version | head -n 1)"
} >"$provenance"

rm "$temporary_directory/vmlinux.h"
chmod 0555 "$collector" "$qualification_workload" "$cgroup_probe"
chmod 0444 "$bpf_object" "$provenance"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM

echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
