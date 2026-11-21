#!/bin/sh
set -eu
umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
[ "$#" -eq 1 ] || { echo "usage: prepare_network_socket_subtree_v01.sh BUILD_LABEL" >&2; exit 2; }
build_label=$1
case "$build_label" in ""|*[!A-Za-z0-9._-]*) echo "unsafe build label" >&2; exit 2;; esac
destination="$project_root/build/network-socket-subtree-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name a trusted regular header}"
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || {
    echo "subtree preparation requires Linux x86_64" >&2; exit 1;
}
[ -s "$vmlinux_header" ] && [ -f "$vmlinux_header" ] && [ ! -L "$vmlinux_header" ] || {
    echo "header must be nonempty, regular and non-symlink" >&2; exit 1;
}
[ ! -e "$destination" ] || { echo "refusing existing destination" >&2; exit 1; }
for command_name in clang cc pkg-config sha256sum cmp mktemp; do
    command -v "$command_name" >/dev/null 2>&1 || exit 1
done
pkg-config --exists libbpf
case "${AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01:-0}" in
    0) set -- ;;
    1) set -- -DAMBIT_NETWORK_UNIX_PATH_CONTEXT_V01=1 ;;
    *) echo "AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01 must be 0 or 1" >&2; exit 2 ;;
esac
mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.network-socket-subtree.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary/vmlinux.h"
libbpf_flags=$(pkg-config --cflags --libs libbpf)
for build_pass in first second; do
    mkdir "$temporary/$build_pass"
    for role in transfer shutdown; do
        clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Wextra -Werror \
            -DAMBIT_NETOP3_SUBTREE=1 -DAMBIT_NETOP3_RING_BYTES=4194304 \
            "$@" \
            "-fdebug-prefix-map=$temporary=/ambit/build" \
            "-fdebug-prefix-map=$project_root=/ambit/source" \
            -I "$temporary" -I "$source_directory" \
            -c "$source_directory/network_socket_${role}_v03.bpf.c" \
            -o "$temporary/$build_pass/network_socket_${role}_subtree.bpf.o"
        # The pkg-config output is intentionally a compiler argument list.
        # shellcheck disable=SC2086
        cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
            -DAMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR=1 \
            "$@" \
            "-fdebug-prefix-map=$project_root=/ambit/source" -I "$source_directory" \
            "$source_directory/network_socket_${role}_collector_v03.c" \
            -o "$temporary/$build_pass/ambit-network-${role}-subtree-v01" $libbpf_flags
    done
done
for artifact in network_socket_transfer_subtree.bpf.o network_socket_shutdown_subtree.bpf.o \
    ambit-network-transfer-subtree-v01 ambit-network-shutdown-subtree-v01; do
    cmp "$temporary/first/$artifact" "$temporary/second/$artifact"
    case "$artifact" in *.bpf.o) chmod 0444 "$temporary/first/$artifact";; *) chmod 0555 "$temporary/first/$artifact";; esac
done
(
    cd "$project_root"
    sha256sum src/ambit/sensors/collector_record_output_v01.h \
        src/ambit/sensors/network/network_socket_transfer_v03.bpf.c \
        src/ambit/sensors/network/network_socket_shutdown_v03.bpf.c \
        src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c \
        src/ambit/sensors/network/network_socket_operation_abi_v03.h \
        src/ambit/sensors/network/network_socket_transfer_collector_v03.c \
        src/ambit/sensors/network/network_socket_shutdown_collector_v03.c \
        src/ambit/sensors/network/network_connect_qualification_collector_v01.c \
        scripts/prepare_network_socket_subtree_v01.sh
) > "$temporary/first/runtime-source-SHA256SUMS"
(
    cd "$temporary/first"
    printf 'schema=ambit.network-socket-subtree-build/v0.1\nbuild_label=%s\n' "$build_label"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    printf 'scope=kernel-cgroup-subtree\nring_capacity_bytes=4194304\n'
    printf 'unix_path_context=%s\n' "${AMBIT_NETWORK_UNIX_PATH_CONTEXT_V01:-0}"
    sha256sum "$vmlinux_header" ./*.bpf.o ./ambit-network-*-subtree-v01 ./runtime-source-SHA256SUMS
    clang --version
    cc --version
    pkg-config --modversion libbpf
) > "$temporary/first/build-provenance.txt"
chmod 0444 "$temporary/first/runtime-source-SHA256SUMS" "$temporary/first/build-provenance.txt"
mv "$temporary/first" "$destination"
printf 'prepared=%s\n' "$destination"
sha256sum "$destination"/*
