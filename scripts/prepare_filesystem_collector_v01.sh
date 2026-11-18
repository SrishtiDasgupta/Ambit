#!/bin/sh
set -eu
umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/filesystem"
if [ "$#" -ne 1 ]; then
    echo "usage: prepare_filesystem_collector_v01.sh BUILD_LABEL" >&2
    exit 2
fi
case "$1" in
    ""|.|..|*[!A-Za-z0-9._-]*) echo "unsafe build label" >&2; exit 2 ;;
esac
optimization=${AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION:-default}
case "$optimization" in
    default) optimization_flag= ;;
    0) optimization_flag=-O0 ;;
    2) optimization_flag=-O2 ;;
    *) echo "AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION must be default, 0 or 2" >&2; exit 2 ;;
esac
write_timing=${AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING:-0}
case "$write_timing" in
    0) timing_flag= ;;
    1) timing_flag=-DAMBIT_FILESYSTEM_WRITE_TIMING_V01=1 ;;
    *) echo "AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING must be 0 or 1" >&2; exit 2 ;;
esac
async_output=${AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT:-0}
case "$async_output" in
    0) async_flag= ;;
    1) async_flag='-pthread -DAMBIT_FILESYSTEM_ASYNC_OUTPUT_V01=1' ;;
    *) echo "AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT must be 0 or 1" >&2; exit 2 ;;
esac
staging_directory="$project_root/build/filesystem-collector-$1"
if [ "$(uname -s)" != Linux ]; then
    echo "filesystem collector preparation requires Linux" >&2
    exit 1
fi
if [ -e "$staging_directory" ] || [ -L "$staging_directory" ]; then
    echo "refusing to replace existing staging directory: $staging_directory" >&2
    exit 1
fi
for command_name in cc pkg-config sha256sum file mktemp; do
    command -v "$command_name" >/dev/null
done
pkg-config --exists libbpf
mkdir -p "$project_root/build"
temporary_directory=$(mktemp -d "$project_root/build/.filesystem-collector.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM
collector="$temporary_directory/ambit-filesystem-collector-v01"
provenance="$temporary_directory/build-provenance.txt"
(
    cd "$project_root"
    sha256sum src/ambit/sensors/collector_record_output_v01.h \
        src/ambit/sensors/collector_async_output_v01.h \
        src/ambit/sensors/filesystem/filesystem_abi_v01.h \
        src/ambit/sensors/filesystem/filesystem_runtime_v01.h \
        src/ambit/sensors/filesystem/filesystem_bpf_load_v01.h \
        src/ambit/sensors/filesystem/filesystem_device_identity_v01.h \
        src/ambit/sensors/filesystem/filesystem_collector_v01.c \
        src/ambit/sensors/filesystem/filesystem_runtime_v01.c \
        src/ambit/sensors/filesystem/filesystem_bpf_load_v01.c
) > "$temporary_directory/runtime-source-SHA256SUMS"
libbpf_flags=$(pkg-config --cflags --libs libbpf)
# Default keeps the existing full-sensor recipe. Optimization is an explicit,
# recorded experiment; the optional flag is selected only by the whitelist above.
# libbpf's pkg-config flags and the optional single optimization flag are split.
# shellcheck disable=SC2086
cc -std=c11 $optimization_flag $timing_flag $async_flag -Wall -Wextra -Werror -pedantic -I "$source_directory" \
    "$source_directory/filesystem_collector_v01.c" \
    "$source_directory/filesystem_runtime_v01.c" \
    "$source_directory/filesystem_bpf_load_v01.c" \
    -o "$collector" $libbpf_flags
(cd "$project_root"; sha256sum -c "$temporary_directory/runtime-source-SHA256SUMS")
file "$collector" | grep -F 'ELF 64-bit' >/dev/null
{
    echo 'schema=ambit.filesystem-collector-build/v0.1'
    echo "build_label=$1"
    echo "compiler_optimization=$optimization"
    echo "diagnostic_write_timing=$write_timing"
    echo "native_async_output=$async_output"
    echo "compiler_flags=-std=c11 ${optimization_flag:+$optimization_flag }${timing_flag:+$timing_flag }${async_flag:+$async_flag }-Wall -Wextra -Werror -pedantic"
    echo 'native_async_budget_bytes=16777216-when-enabled-on-pipe-output'
    echo "build_script_sha256=$(sha256sum "$script_directory/prepare_filesystem_collector_v01.sh" | cut -d ' ' -f 1)"
    echo 'output_batch_records=64'
    echo 'bpf_object=not-built-use-explicitly-pinned-existing-object'
    echo "collector_sha256=$(sha256sum "$collector" | cut -d ' ' -f 1)"
    echo "runtime_source_manifest_sha256=$(sha256sum "$temporary_directory/runtime-source-SHA256SUMS" | cut -d ' ' -f 1)"
    echo "libbpf_version=$(pkg-config --modversion libbpf)"
    echo "cc_version=$(cc --version | head -n 1)"
} > "$provenance"
chmod 0555 "$collector"
chmod 0444 "$provenance" "$temporary_directory/runtime-source-SHA256SUMS"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM
echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
