#!/bin/sh
set -eu
umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
[ "$#" -le 1 ] || { echo "usage: prepare_network_dns_dynamic_v02.sh [BUILD_LABEL]" >&2; exit 2; }
build_label="${1:-v02}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*) echo "unsafe build label" >&2; exit 2 ;;
esac
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name a trusted regular vmlinux.h}"
destination="$project_root/build/network-dns-dynamic-$build_label"
[ "$(uname -s)" = Linux ] || { echo "DNS native preparation requires Linux" >&2; exit 1; }
[ "$(uname -m)" = x86_64 ] || { echo "DNS native preparation currently requires x86_64" >&2; exit 1; }
[ -f "$vmlinux_header" ] && [ -s "$vmlinux_header" ] && [ ! -L "$vmlinux_header" ] || {
    echo "AMBIT_VMLINUX_H must be a nonempty regular non-symlink file" >&2; exit 1;
}
[ ! -e "$destination" ] || { echo "refusing existing build: $destination" >&2; exit 1; }
for command_name in clang cc pkg-config sha256sum cmp file mktemp; do
    command -v "$command_name" >/dev/null 2>&1 || { echo "missing command: $command_name" >&2; exit 1; }
done
pkg-config --exists libbpf
mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.network-dns-dynamic.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary/vmlinux.h"
for build_pass in first second; do
    clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Wextra -Werror \
        "-fdebug-prefix-map=$temporary=/ambit/build" "-fdebug-prefix-map=$project_root=/ambit/source" \
        -I "$temporary" -I "$source_directory" \
        -c "$source_directory/network_dns_dynamic_v02.bpf.c" -o "$temporary/$build_pass.bpf.o"
    libbpf_flags=$(pkg-config --cflags --libs libbpf)
    # libbpf's pkg-config value is intentionally a compiler/linker argument list.
    # shellcheck disable=SC2086
    cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
        "-fdebug-prefix-map=$project_root=/ambit/source" -I "$source_directory" \
        "$source_directory/network_dns_dynamic_collector_v02.c" -o "$temporary/$build_pass.collector" $libbpf_flags
done
cmp "$temporary/first.bpf.o" "$temporary/second.bpf.o"
cmp "$temporary/first.collector" "$temporary/second.collector"
mv "$temporary/first.bpf.o" "$temporary/network_dns_dynamic_v02.bpf.o"
mv "$temporary/first.collector" "$temporary/ambit-network-dns-dynamic-v02"
rm "$temporary/second.bpf.o" "$temporary/second.collector" "$temporary/vmlinux.h"
file "$temporary/network_dns_dynamic_v02.bpf.o" | grep -F eBPF >/dev/null
file "$temporary/ambit-network-dns-dynamic-v02" | grep -F 'ELF 64-bit' >/dev/null
(
    cd "$project_root"
    sha256sum src/ambit/sensors/collector_record_output_v01.h \
        src/ambit/sensors/network/network_dns_dynamic_abi_v02.h \
        src/ambit/sensors/network/network_dns_dynamic_v02.bpf.c \
        src/ambit/sensors/network/network_dns_dynamic_collector_v02.c \
        src/ambit/network_dns_dynamic_capture.py
) > "$temporary/runtime-source-SHA256SUMS"
{
    echo "schema=ambit.network-dns-dynamic-build/v0.2"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$temporary/ambit-network-dns-dynamic-v02" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$temporary/network_dns_dynamic_v02.bpf.o" | cut -d ' ' -f 1)"
    echo "runtime_source_manifest_sha256=$(sha256sum "$temporary/runtime-source-SHA256SUMS" | cut -d ' ' -f 1)"
    echo "ring_capacity_bytes=4194304"
    echo "poll_milliseconds=25"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | sed -n '1p')"
    echo "cc_version=$(cc --version | sed -n '1p')"
} > "$temporary/build-provenance.txt"
chmod 0555 "$temporary/ambit-network-dns-dynamic-v02"
chmod 0444 "$temporary/network_dns_dynamic_v02.bpf.o" "$temporary/runtime-source-SHA256SUMS" "$temporary/build-provenance.txt"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
echo "prepared=$destination"
sha256sum "$destination"/*
