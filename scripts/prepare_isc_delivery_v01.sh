#!/bin/bash
# Build the six userspace roles from the staged sensors tree. All kernel objects
# are supplied separately from the verified Stage D release.
set -euo pipefail
sensors=${1:?sensor source directory}
out=${2:?fresh output directory}
mkdir -m 0755 "$out"
flags=(-std=c11 -D_POSIX_C_SOURCE=200809L -DAMBIT_DELIVERY_BATCH_V01 -Wall -Wextra -Werror -pedantic)
read -ra libs <<< "$(pkg-config --libs libbpf)"
read -ra inc <<< "$(pkg-config --cflags libbpf)"
build() { local role=$1; shift; cc "${inc[@]}" "${flags[@]}" "$@" -o "$out/$role" "${libs[@]}"; }
pr="$sensors/process_lifecycle"
fs="$sensors/filesystem"
net="$sensors/network"
proc_sources=(collector_main readiness collector linux_metadata_system_provider linux_metadata_system linux_metadata metadata
             bpf_runtime bpf_load decoder health_builder stream_writer control_jsonl event_jsonl json_writer)
proc_files=()
for f in "${proc_sources[@]}"; do proc_files+=("$pr/${f}_v01.c"); done
build process_collector "${proc_files[@]}" -lcrypto
build successful_exec_collector -O2 -DAMBIT_SUCCESSFUL_EXEC_E1 "$pr/successful_exec_collector_v01.c" "$pr/bpf_load_v01.c" "$pr/json_writer_v01.c"
for kind in synchronous async; do
    fs_flags=()
    if [[ $kind == async ]]; then fs_flags=(-pthread -DAMBIT_FILESYSTEM_ASYNC_OUTPUT_V01=1); fi
    build "filesystem_$kind" -O2 "${fs_flags[@]}" "$fs/filesystem_collector_v01.c" "$fs/filesystem_runtime_v01.c" "$fs/filesystem_bpf_load_v01.c"
done
build network_connect_shutdown_collector -O2 -DAMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR=1 "$net/network_socket_shutdown_collector_v03.c"
build network_lifecycle_transfer_collector -O2 -DAMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR=1 "$net/network_socket_transfer_collector_v03.c"
build network_dns_collector -O2 "$net/network_dns_dynamic_collector_v02.c"
cd "$out"
sha256sum *_collector filesystem_* > SHA256SUMS
