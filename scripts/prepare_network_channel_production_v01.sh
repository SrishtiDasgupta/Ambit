#!/bin/sh
set -eu
umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
cgroup_source="$project_root/src/ambit/sensors/process_lifecycle/calibration_cgroup_id_v01.c"

[ "$#" -le 1 ] || {
    echo "usage: prepare_network_channel_production_v01.sh [BUILD_LABEL]" >&2
    exit 2
}
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*) echo "invalid BUILD_LABEL" >&2; exit 2 ;;
esac

destination="$project_root/build/network-channel-production-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"
[ "$(uname -s)" = Linux ] || {
    echo "production network channel preparation requires Linux" >&2
    exit 1
}
for command_name in clang cc file pkg-config sha256sum mktemp; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "required command is unavailable: $command_name" >&2
        exit 1
    }
done
[ -f "$vmlinux_header" ] && [ ! -L "$vmlinux_header" ] || {
    echo "AMBIT_VMLINUX_H must be a regular non-symlink file" >&2
    exit 1
}
[ ! -e "$destination" ] || {
    echo "refusing to replace existing staging directory: $destination" >&2
    exit 1
}
pkg-config --exists libbpf

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.network-channel-production.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary/vmlinux.h"

production_ring_bytes=4194304
common_bpf_flags="-g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror -DAMBIT_NETOP3_RING_BYTES=$production_ring_bytes -DAMBIT_NETWORK_DNS_RING_BYTES=$production_ring_bytes"
for source_name in network_socket_transfer_v03 network_socket_shutdown_v03 network_dns_calibration_v01; do
    # shellcheck disable=SC2086
    clang $common_bpf_flags \
        -fdebug-prefix-map="$temporary"=/ambit/build \
        -fdebug-prefix-map="$project_root"=/ambit/source \
        -I "$temporary" -I "$source_directory" \
        -c "$source_directory/$source_name.bpf.c" \
        -o "$temporary/$source_name.bpf.o"
done

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$source_directory/network_socket_transfer_collector_v03.c" \
    -o "$temporary/ambit-network-lifecycle-transfer-collector-v01" $libbpf_flags
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$source_directory/network_socket_shutdown_collector_v03.c" \
    -o "$temporary/ambit-network-connect-shutdown-collector-v01" $libbpf_flags
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$source_directory/network_dns_calibration_collector_v01.c" \
    -o "$temporary/ambit-network-dns-collector-v01" $libbpf_flags
cc -std=c11 -Wall -Wextra -Werror -pedantic \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$cgroup_source" -o "$temporary/ambit-network-cgroup-id-v01"
cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$source_directory/network_channel_qualification_workload_v01.c" \
    -o "$temporary/network-channel-qualification-workload-v01"
cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
    -fdebug-prefix-map="$project_root"=/ambit/source \
    "$source_directory/network_channel_lifecycle_subject_v01.c" \
    -o "$temporary/ambit-network-channel-lifecycle-subject-v01"
for mode_binding in \
    readiness-exit:1 \
    readiness-timeout:2 \
    shutdown-timeout:3 \
    invalid-exit:4; do
    mode_name=${mode_binding%%:*}
    mode_value=${mode_binding##*:}
    cc -std=c11 -Wall -Wextra -Werror -pedantic -static \
        -DAMBIT_NETWORK_CHANNEL_FAULT_MODE="$mode_value" \
        -fdebug-prefix-map="$project_root"=/ambit/source \
        "$source_directory/network_channel_lifecycle_fault_v01.c" \
        -o "$temporary/ambit-network-channel-fault-$mode_name-v01"
done

for artifact in \
    network_socket_transfer_v03.bpf.o \
    network_socket_shutdown_v03.bpf.o \
    network_dns_calibration_v01.bpf.o; do
    file "$temporary/$artifact" | grep -F "eBPF" >/dev/null
done
for artifact in \
    ambit-network-lifecycle-transfer-collector-v01 \
    ambit-network-connect-shutdown-collector-v01 \
    ambit-network-dns-collector-v01 \
    ambit-network-cgroup-id-v01 \
    network-channel-qualification-workload-v01 \
    ambit-network-channel-lifecycle-subject-v01 \
    ambit-network-channel-fault-readiness-exit-v01 \
    ambit-network-channel-fault-readiness-timeout-v01 \
    ambit-network-channel-fault-shutdown-timeout-v01 \
    ambit-network-channel-fault-invalid-exit-v01; do
    file "$temporary/$artifact" | grep -F "ELF 64-bit" >/dev/null
done

(
    cd "$project_root"
    sha256sum \
        src/ambit/sensors/collector_record_output_v01.h \
        src/ambit/network_channel_capture.py \
        src/ambit/network_channel_capture_run.py \
        src/ambit/network_channel_runtime.py \
        src/ambit/network_channel_runtime_linux.py \
        src/ambit/network_channel_qualification.py \
        src/ambit/network_channel_qualification_linux.py \
        src/ambit/network_channel_qualification_linux_cli.py \
        src/ambit/network_channel_qualification_verifier.py \
        src/ambit/network_channel_qualification_verifier_cli.py \
        src/ambit/network_channel_lifecycle_qualification.py \
        src/ambit/network_channel_lifecycle_qualification_linux.py \
        src/ambit/network_channel_lifecycle_qualification_linux_cli.py \
        src/ambit/network_channel_lifecycle_qualification_verifier_cli.py \
        src/ambit/network_channel_lifecycle_campaign.py \
        src/ambit/network_channel_lifecycle_campaign_cli.py \
        src/ambit/network_channel_preservation.py \
        src/ambit/network_channel_preservation_cli.py \
        src/ambit/network_connect_qualification_capture.py \
        src/ambit/network_dns_calibration_capture.py \
        src/ambit/network_dns_packet_projection.py \
        src/ambit/network_socket_operation_v03.py \
        src/ambit/schemas/network_sensor_records.py \
        src/ambit/storage/json_sensor_bundle.py \
        src/ambit/storage/jsonl_network_sensor_records.py \
        > "$temporary/runtime-source-SHA256SUMS"
)

{
    echo "schema=ambit.network-channel-production-build/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "production_ring_buffer_capacity_bytes=$production_ring_bytes"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    for source_name in \
        network_socket_operation_abi_v03.h \
        network_socket_listen_accept_v03.bpf.c \
        network_socket_transfer_v03.bpf.c \
        network_socket_shutdown_v03.bpf.c \
        network_socket_transfer_collector_v03.c \
        network_socket_shutdown_collector_v03.c \
        network_connect_qualification_collector_v01.c \
        network_dns_calibration_abi_v01.h \
        network_dns_calibration_v01.bpf.c \
        network_dns_calibration_collector_v01.c; do
        echo "${source_name}_sha256=$(sha256sum "$source_directory/$source_name" | cut -d ' ' -f 1)"
    done
    echo "network_channel_qualification_workload_v01.c_sha256=$(sha256sum "$source_directory/network_channel_qualification_workload_v01.c" | cut -d ' ' -f 1)"
    echo "network_channel_lifecycle_subject_v01.c_sha256=$(sha256sum "$source_directory/network_channel_lifecycle_subject_v01.c" | cut -d ' ' -f 1)"
    echo "network_channel_lifecycle_fault_v01.c_sha256=$(sha256sum "$source_directory/network_channel_lifecycle_fault_v01.c" | cut -d ' ' -f 1)"
    echo "cgroup_source_sha256=$(sha256sum "$cgroup_source" | cut -d ' ' -f 1)"
    for artifact in \
        ambit-network-lifecycle-transfer-collector-v01 \
        network_socket_transfer_v03.bpf.o \
        ambit-network-connect-shutdown-collector-v01 \
        network_socket_shutdown_v03.bpf.o \
        ambit-network-dns-collector-v01 \
        network_dns_calibration_v01.bpf.o \
        ambit-network-cgroup-id-v01 \
        network-channel-qualification-workload-v01 \
        ambit-network-channel-lifecycle-subject-v01 \
        ambit-network-channel-fault-readiness-exit-v01 \
        ambit-network-channel-fault-readiness-timeout-v01 \
        ambit-network-channel-fault-shutdown-timeout-v01 \
        ambit-network-channel-fault-invalid-exit-v01 \
        runtime-source-SHA256SUMS; do
        echo "${artifact}_sha256=$(sha256sum "$temporary/$artifact" | cut -d ' ' -f 1)"
    done
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | sed -n '1p')"
    echo "cc_version=$(cc --version | sed -n '1p')"
} > "$temporary/build-provenance.txt"

rm "$temporary/vmlinux.h"
chmod 0555 \
    "$temporary/ambit-network-lifecycle-transfer-collector-v01" \
    "$temporary/ambit-network-connect-shutdown-collector-v01" \
    "$temporary/ambit-network-dns-collector-v01" \
    "$temporary/ambit-network-cgroup-id-v01" \
    "$temporary/network-channel-qualification-workload-v01" \
    "$temporary/ambit-network-channel-lifecycle-subject-v01" \
    "$temporary/ambit-network-channel-fault-readiness-exit-v01" \
    "$temporary/ambit-network-channel-fault-readiness-timeout-v01" \
    "$temporary/ambit-network-channel-fault-shutdown-timeout-v01" \
    "$temporary/ambit-network-channel-fault-invalid-exit-v01"
chmod 0444 \
    "$temporary/network_socket_transfer_v03.bpf.o" \
    "$temporary/network_socket_shutdown_v03.bpf.o" \
    "$temporary/network_dns_calibration_v01.bpf.o" \
    "$temporary/runtime-source-SHA256SUMS" \
    "$temporary/build-provenance.txt"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
echo "prepared=$destination"
sha256sum "$destination"/*
