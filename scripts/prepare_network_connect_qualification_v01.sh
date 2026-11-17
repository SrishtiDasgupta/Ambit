#!/bin/sh
set -eu

umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
process_source_directory="$project_root/src/ambit/sensors/process_lifecycle"
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_network_connect_qualification_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
staging_directory="$project_root/build/network-connect-qualification-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "network connect qualification preparation requires Linux" >&2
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
temporary_directory=$(mktemp -d "$project_root/build/.network-connect-qualification.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM

ln -s "$vmlinux_header" "$temporary_directory/vmlinux.h"
bpf_object="$temporary_directory/network_connect_qualification_v01.bpf.o"
collector="$temporary_directory/ambit-network-connect-qualification-collector-v01"
workload="$temporary_directory/network-qualification-connect-workload-v01"
cgroup_probe="$temporary_directory/ambit-network-cgroup-id-v01"
provenance="$temporary_directory/build-provenance.txt"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/network_connect_qualification_v01.bpf.c" \
    -o "$bpf_object"

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# libbpf's pkg-config output is a compiler/linker flag list and is intentionally split.
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/network_connect_qualification_collector_v01.c" \
    -o "$collector" $libbpf_flags

cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    "$source_directory/network_qualification_connect_workload_v01.c" \
    -o "$workload"

cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$process_source_directory/calibration_cgroup_id_v01.c" \
    -o "$cgroup_probe"

file "$bpf_object" | grep -F "eBPF" >/dev/null
file "$collector" | grep -F "ELF 64-bit" >/dev/null
file "$workload" | grep -F "statically linked" >/dev/null
file "$cgroup_probe" | grep -F "ELF 64-bit" >/dev/null

{
    echo "schema=ambit.network-connect-qualification-build/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    echo "abi_source_sha256=$(sha256sum "$source_directory/connect_qualification_abi_v01.h" | cut -d ' ' -f 1)"
    echo "bpf_source_sha256=$(sha256sum "$source_directory/network_connect_qualification_v01.bpf.c" | cut -d ' ' -f 1)"
    echo "collector_source_sha256=$(sha256sum "$source_directory/network_connect_qualification_collector_v01.c" | cut -d ' ' -f 1)"
    echo "workload_source_sha256=$(sha256sum "$source_directory/network_qualification_connect_workload_v01.c" | cut -d ' ' -f 1)"
    echo "cgroup_probe_source_sha256=$(sha256sum "$process_source_directory/calibration_cgroup_id_v01.c" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$bpf_object" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "workload_sha256=$(sha256sum "$workload" | cut -d ' ' -f 1)"
    echo "cgroup_probe_sha256=$(sha256sum "$cgroup_probe" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | head -n 1)"
    echo "cc_version=$(cc --version | head -n 1)"
} >"$provenance"

rm "$temporary_directory/vmlinux.h"
chmod 0555 "$collector" "$workload" "$cgroup_probe"
chmod 0444 "$bpf_object" "$provenance"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM

echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
