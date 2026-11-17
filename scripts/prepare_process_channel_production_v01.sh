#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/process_lifecycle"
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_process_channel_production_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
staging_directory="$project_root/build/process-channel-production-$build_label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "process channel production preparation requires Linux" >&2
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
if [ -e "$staging_directory" ]; then
    echo "refusing to replace existing staging directory: $staging_directory" >&2
    exit 1
fi
pkg-config --exists libbpf

mkdir -p "$project_root/build"
temporary_directory=$(mktemp -d "$project_root/build/.process-channel-production.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary_directory/vmlinux.h"

bpf_object="$temporary_directory/process_lifecycle_v01.bpf.o"
collector="$temporary_directory/ambit-process-collector-v01"
workload="$temporary_directory/process-stress-workload-v01"
launcher="$temporary_directory/ambit-calibration-launch-v01"
cgroup_probe="$temporary_directory/ambit-calibration-cgroup-id-v01"
source_manifest="$temporary_directory/runtime-source-SHA256SUMS"
provenance="$temporary_directory/build-provenance.txt"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
    "-fdebug-prefix-map=$temporary_directory=/build/ambit-process-channel" \
    "-fdebug-prefix-map=$project_root=/src/ambit" \
    -I "$temporary_directory" -I "$source_directory" \
    -c "$source_directory/process_lifecycle_v01.bpf.c" \
    -o "$bpf_object"

libbpf_flags=$(pkg-config --cflags --libs libbpf)
# libbpf's pkg-config value is intentionally a compiler/linker argument list.
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/collector_main_v01.c" \
    "$source_directory/readiness_v01.c" \
    "$source_directory/collector_v01.c" \
    "$source_directory/linux_metadata_system_provider_v01.c" \
    "$source_directory/linux_metadata_system_v01.c" \
    "$source_directory/linux_metadata_v01.c" \
    "$source_directory/metadata_v01.c" \
    "$source_directory/bpf_runtime_v01.c" \
    "$source_directory/bpf_load_v01.c" \
    "$source_directory/decoder_v01.c" \
    "$source_directory/health_builder_v01.c" \
    "$source_directory/stream_writer_v01.c" \
    "$source_directory/control_jsonl_v01.c" \
    "$source_directory/event_jsonl_v01.c" \
    "$source_directory/json_writer_v01.c" \
    -o "$collector" $libbpf_flags -lcrypto

cc -std=c11 -Wall -Wextra -Werror -pedantic -O2 -pthread \
    "$source_directory/process_stress_workload_v01.c" -o "$workload"
cc -std=c11 -Wall -Wextra -Werror -pedantic -O2 \
    "$source_directory/calibration_launch_v01.c" -o "$launcher"
cc -std=c11 -Wall -Wextra -Werror -pedantic -O2 \
    "$source_directory/calibration_cgroup_id_v01.c" -o "$cgroup_probe"

file "$bpf_object" | grep -F "eBPF" >/dev/null
for executable in "$collector" "$workload" "$launcher" "$cgroup_probe"; do
    file "$executable" | grep -F "ELF 64-bit" >/dev/null
done

(
    cd "$project_root"
    sha256sum src/ambit/sensors/collector_record_output_v01.h
    find src/ambit/sensors/process_lifecycle -type f -print0 \
        | sort -z \
        | xargs -0 sha256sum
) >"$source_manifest"

{
    echo "schema=ambit.process-channel-production-build/v0.1"
    echo "collector_record_output_v01.h_sha256=$(sha256sum "$project_root/src/ambit/sensors/collector_record_output_v01.h" | cut -d ' ' -f 1)"
    echo "build_label=$build_label"
    echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
    echo "runtime_source_manifest_sha256=$(sha256sum "$source_manifest" | cut -d ' ' -f 1)"
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "bpf_object_sha256=$(sha256sum "$bpf_object" | cut -d ' ' -f 1)"
    echo "workload_sha256=$(sha256sum "$workload" | cut -d ' ' -f 1)"
    echo "launcher_sha256=$(sha256sum "$launcher" | cut -d ' ' -f 1)"
    echo "cgroup_probe_sha256=$(sha256sum "$cgroup_probe" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "clang_version=$(clang --version | sed -n '1p')"
    echo "cc_version=$(cc --version | sed -n '1p')"
} >"$provenance"

rm "$temporary_directory/vmlinux.h"
chmod 0555 "$collector" "$workload" "$launcher" "$cgroup_probe"
chmod 0444 "$bpf_object" "$source_manifest" "$provenance"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM

echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
