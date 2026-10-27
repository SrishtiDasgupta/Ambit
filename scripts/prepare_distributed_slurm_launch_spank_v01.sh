#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_distributed_slurm_launch_spank_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac

cc_command="${AMBIT_CC:-cc}"
python="${AMBIT_PYTHON:-/usr/bin/python3.10}"
slurm_include="${AMBIT_SLURM_INCLUDE:-/usr/include}"
source="$project_root/src/ambit/slurm_spank/distributed_launch_v01.c"
header="$slurm_include/slurm/spank.h"
destination="$project_root/build/distributed-slurm-launch-spank-$build_label"

for command_name in cmp file mktemp sha256sum; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "required command is unavailable: $command_name" >&2
        exit 1
    }
done
if ! command -v "$cc_command" >/dev/null 2>&1; then
    echo "AMBIT_CC is unavailable: $cc_command" >&2
    exit 1
fi
if [ ! -x "$python" ] || [ -L "$python" ]; then
    echo "AMBIT_PYTHON must name an executable regular non-symlink file" >&2
    exit 1
fi
if [ ! -f "$header" ] || [ -L "$header" ]; then
    echo "Slurm SPANK header is unavailable or unsafe: $header" >&2
    exit 1
fi
if [ -e "$destination" ]; then
    echo "refusing to replace existing staging directory: $destination" >&2
    exit 1
fi

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.distributed-slurm-launch-spank.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
first="$temporary/first.so"
second="$temporary/second.so"
plugin="$temporary/ambit-distributed-launch-spank-v01.so"
provenance="$temporary/build-provenance.txt"
helper_first="$temporary/helper-first.pyz"
helper_second="$temporary/helper-second.pyz"
helper="$temporary/ambit-slurm-launch-hook-v01.pyz"
daemon_first="$temporary/daemon-first.pyz"
daemon_second="$temporary/daemon-second.pyz"
daemon="$temporary/ambit-distributed-launch-daemon-v01.pyz"

build_one() {
    output=$1
    "$cc_command" -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
        -fPIC -shared -Wl,--build-id=none -I "$slurm_include" \
        "$source" -o "$output"
}
build_one "$first"
build_one "$second"
if ! cmp -s "$first" "$second"; then
    echo "reproducible SPANK build disagrees" >&2
    exit 1
fi
mv "$first" "$plugin"
rm -f "$second"
(cd "$project_root" && "$python" -m \
    src.ambit.production_distributed_slurm_hook_zipapp \
    --repository-root "$project_root" --output "$helper_first" >/dev/null)
(cd "$project_root" && "$python" -m \
    src.ambit.production_distributed_slurm_hook_zipapp \
    --repository-root "$project_root" --output "$helper_second" >/dev/null)
if ! cmp -s "$helper_first" "$helper_second"; then
    echo "reproducible hook helper build disagrees" >&2
    exit 1
fi
mv "$helper_first" "$helper"
rm -f "$helper_second"
(
    cd "$project_root" && "$python" -m \
        src.ambit.production_distributed_launch_daemon_zipapp \
        --repository-root "$project_root" --output "$daemon_first" >/dev/null
)
(
    cd "$project_root" && "$python" -m \
        src.ambit.production_distributed_launch_daemon_zipapp \
        --repository-root "$project_root" --output "$daemon_second" >/dev/null
)
if ! cmp -s "$daemon_first" "$daemon_second"; then
    echo "reproducible launch daemon build disagrees" >&2
    exit 1
fi
mv "$daemon_first" "$daemon"
rm -f "$daemon_second"
"$helper" --help >/dev/null
"$daemon" --help >/dev/null
file "$plugin" | grep -Eq 'shared object|dynamically linked shared library' || {
    echo "SPANK artifact is not a shared library" >&2
    exit 1
}
{
    echo "schema=ambit.distributed-slurm-launch-spank-build/v0.1"
    echo "build_label=$build_label"
    echo "source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1)"
    echo "spank_header_sha256=$(sha256sum "$header" | cut -d ' ' -f 1)"
    echo "plugin_sha256=$(sha256sum "$plugin" | cut -d ' ' -f 1)"
    echo "helper_sha256=$(sha256sum "$helper" | cut -d ' ' -f 1)"
    echo "daemon_sha256=$(sha256sum "$daemon" | cut -d ' ' -f 1)"
    echo "python_sha256=$(sha256sum "$python" | cut -d ' ' -f 1)"
    echo "cc_version=$($cc_command --version | sed -n '1p')"
} >"$provenance"
chmod 0555 "$plugin"
chmod 0555 "$helper"
chmod 0555 "$daemon"
chmod 0444 "$provenance"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM

echo "prepared=$destination"
sha256sum "$destination"/*
