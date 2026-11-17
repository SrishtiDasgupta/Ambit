#!/bin/sh
set -eu

umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
process_source_directory="$project_root/src/ambit/sensors/process_lifecycle"
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_network_connect_qualification_v02.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v02}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
staging_directory="$project_root/build/network-connect-qualification-v02-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "network connect qualification v0.2 preparation requires Linux" >&2
    exit 1
fi
for command_name in clang cc file pkg-config sha256sum mktemp; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "required command is unavailable: $command_name" >&2
        exit 1
    }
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
temporary_directory=$(mktemp -d "$project_root/build/.network-connect-qualification-v02.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary_directory/vmlinux.h"

bpf_object="$temporary_directory/network_connect_qualification_v02.bpf.o"
collector="$temporary_directory/ambit-network-connect-qualification-collector-v02"
cgroup_probe="$temporary_directory/ambit-network-cgroup-id-v01"
workload="$temporary_directory/network-qualification-connect-workload-v02"
denial_policy_bpf_object="$temporary_directory/network_connect_denial_policy_v01.bpf.o"
denial_policy_loader="$temporary_directory/ambit-network-connect-denial-policy-v01"
provenance="$temporary_directory/build-provenance.txt"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    -fdebug-prefix-map="$temporary_directory"=/ambit/build \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/network_connect_qualification_v02.bpf.c" \
    -o "$bpf_object"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    -fdebug-prefix-map="$temporary_directory"=/ambit/build \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/network_connect_denial_policy_v01.bpf.c" \
    -o "$denial_policy_bpf_object"

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/network_connect_qualification_collector_v02.c" \
    -o "$collector" $libbpf_flags

# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$source_directory/network_connect_denial_policy_loader_v01.c" \
    -o "$denial_policy_loader" $libbpf_flags

cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$process_source_directory/calibration_cgroup_id_v01.c" \
    -o "$cgroup_probe"

cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    "$source_directory/network_qualification_connect_workload_v02.c" \
    -o "$workload"

file "$bpf_object" | grep -F "eBPF" >/dev/null
file "$denial_policy_bpf_object" | grep -F "eBPF" >/dev/null
file "$collector" | grep -F "ELF 64-bit" >/dev/null
file "$denial_policy_loader" | grep -F "ELF 64-bit" >/dev/null
file "$cgroup_probe" | grep -F "ELF 64-bit" >/dev/null
file "$workload" | grep -F "statically linked" >/dev/null

{
    echo "schema=ambit.network-connect-qualification-build/v0.2"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    for source_name in connect_qualification_abi_v02.h \
        network_connect_qualification_v02.bpf.c \
        network_connect_qualification_collector_v01.c \
        network_connect_qualification_collector_v02.c \
        network_connect_denial_policy_v01.bpf.c \
        network_connect_denial_policy_loader_v01.c \
        network_qualification_connect_workload_v02.c; do
        echo "${source_name}_sha256=$(sha256sum "$source_directory/$source_name" | cut -d ' ' -f 1)"
    done
    echo "bpf_object_sha256=$(sha256sum "$bpf_object" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "cgroup_probe_sha256=$(sha256sum "$cgroup_probe" | cut -d ' ' -f 1)"
    echo "workload_sha256=$(sha256sum "$workload" | cut -d ' ' -f 1)"
    echo "denial_policy_bpf_object_sha256=$(sha256sum "$denial_policy_bpf_object" | cut -d ' ' -f 1)"
    echo "denial_policy_loader_sha256=$(sha256sum "$denial_policy_loader" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | head -n 1)"
    echo "cc_version=$(cc --version | head -n 1)"
} >"$provenance"

rm "$temporary_directory/vmlinux.h"
chmod 0555 "$collector" "$cgroup_probe" "$workload" "$denial_policy_loader"
chmod 0444 "$bpf_object" "$denial_policy_bpf_object" "$provenance"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM

echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
