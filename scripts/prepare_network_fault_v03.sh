#!/bin/sh
set -eu
umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
process_source_directory="$project_root/src/ambit/sensors/process_lifecycle"
[ "$#" -le 1 ] || { echo "usage: prepare_network_fault_v03.sh [BUILD_LABEL]" >&2; exit 2; }
build_label="${1:-v03}"
case "$build_label" in ""|*[!A-Za-z0-9._-]*) echo "invalid BUILD_LABEL" >&2; exit 2 ;; esac
staging_directory="$project_root/build/network-fault-v03-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"
[ "$(uname -s)" = Linux ] || { echo "network fault v0.3 preparation requires Linux" >&2; exit 1; }
[ -f "$vmlinux_header" ] && [ ! -L "$vmlinux_header" ] || { echo "unsafe vmlinux header" >&2; exit 1; }
[ ! -e "$staging_directory" ] || { echo "refusing to replace existing staging directory: $staging_directory" >&2; exit 1; }
pkg-config --exists libbpf
mkdir -p "$project_root/build"
temporary_directory=$(mktemp -d "$project_root/build/.network-fault-v03.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary_directory/vmlinux.h"
clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    -fdebug-prefix-map="$temporary_directory"=/ambit/build \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/network_socket_loss_v03.bpf.c" \
    -o "$temporary_directory/network_socket_loss_v03.bpf.o"
clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    -fdebug-prefix-map="$temporary_directory"=/ambit/build \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/network_socket_interruption_v03.bpf.c" \
    -o "$temporary_directory/network_socket_interruption_v03.bpf.o"
libbpf_flags=$(pkg-config --cflags --libs libbpf)
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/network_socket_loss_collector_v03.c" \
    -o "$temporary_directory/ambit-network-loss-collector-v03" $libbpf_flags
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/network_socket_interruption_collector_v03.c" \
    -o "$temporary_directory/ambit-network-interruption-collector-v03" $libbpf_flags
cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    "$source_directory/network_qualification_loss_workload_v03.c" \
    -o "$temporary_directory/network-qualification-loss-workload-v03"
cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    "$source_directory/network_qualification_interruption_workload_v03.c" \
    -o "$temporary_directory/network-qualification-interruption-workload-v03"
cc -std=c11 -Wall -Wextra -Werror -pedantic \
    "$process_source_directory/calibration_cgroup_id_v01.c" \
    -o "$temporary_directory/ambit-network-cgroup-id-v01"
{
    echo "schema=ambit.network-fault-build/v0.3"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    for source in \
        network_connect_qualification_collector_v01.c \
        network_qualification_connect_stress_workload_v03.c \
        network_qualification_interruption_workload_v03.c \
        network_qualification_loss_workload_v03.c \
        network_socket_interruption_collector_v03.c \
        network_socket_interruption_v03.bpf.c \
        network_socket_listen_accept_v03.bpf.c \
        network_socket_loss_collector_v03.c \
        network_socket_loss_v03.bpf.c \
        network_socket_operation_abi_v03.h; do
        echo "source_${source}_sha256=$(sha256sum "$source_directory/$source" | cut -d ' ' -f 1)"
    done
    echo "source_calibration_cgroup_id_v01.c_sha256=$(sha256sum "$process_source_directory/calibration_cgroup_id_v01.c" | cut -d ' ' -f 1)"
    for path in "$temporary_directory"/*; do
        [ "$(basename "$path")" = vmlinux.h ] || echo "$(basename "$path")_sha256=$(sha256sum "$path" | cut -d ' ' -f 1)"
    done
} > "$temporary_directory/build-provenance.txt"
rm "$temporary_directory/vmlinux.h"
chmod 0555 "$temporary_directory"/ambit-* "$temporary_directory"/network-qualification-*-workload-v03
chmod 0444 "$temporary_directory"/*.bpf.o "$temporary_directory/build-provenance.txt"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM
echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
