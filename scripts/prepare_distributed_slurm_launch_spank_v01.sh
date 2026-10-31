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
source="$project_root/src/ambit/slurm_spank/distributed_launch_v03.c"
header="$slurm_include/slurm/spank.h"
slurm_header="$slurm_include/slurm/slurm.h"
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
for required_header in "$header" "$slurm_header"; do
    if [ ! -f "$required_header" ] || [ -L "$required_header" ]; then
        echo "Slurm header is unavailable or unsafe: $required_header" >&2
        exit 1
    fi
done
if [ -e "$destination" ]; then
    echo "refusing to replace existing staging directory: $destination" >&2
    exit 1
fi

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.distributed-slurm-launch-spank.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
first="$temporary/first.so"
second="$temporary/second.so"
plugin="$temporary/ambit-distributed-launch-spank-v03.so"
provenance="$temporary/build-provenance.txt"
helper_first="$temporary/helper-first.pyz"
helper_second="$temporary/helper-second.pyz"
helper="$temporary/ambit-slurm-launch-hook-v03.pyz"
admission_first="$temporary/admission-first.pyz"
admission_second="$temporary/admission-second.pyz"
admission="$temporary/ambit-native-slurm-admission-service-v01.pyz"
native_launch_first="$temporary/native-launch-first.pyz"
native_launch_second="$temporary/native-launch-second.pyz"
native_launch="$temporary/ambit-native-launch-service-v01.pyz"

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
(cd "$project_root" && "$python" -m \
    src.ambit.production_native_slurm_admission_zipapp \
    --repository-root "$project_root" --output "$admission_first" >/dev/null)
(cd "$project_root" && "$python" -m \
    src.ambit.production_native_slurm_admission_zipapp \
    --repository-root "$project_root" --output "$admission_second" >/dev/null)
if ! cmp -s "$admission_first" "$admission_second"; then
    echo "reproducible admission service build disagrees" >&2
    exit 1
fi
mv "$admission_first" "$admission"
rm -f "$admission_second"
(cd "$project_root" && "$python" -m \
    src.ambit.production_native_launch_service_zipapp \
    --repository-root "$project_root" --output "$native_launch_first" >/dev/null)
(cd "$project_root" && "$python" -m \
    src.ambit.production_native_launch_service_zipapp \
    --repository-root "$project_root" --output "$native_launch_second" >/dev/null)
if ! cmp -s "$native_launch_first" "$native_launch_second"; then
    echo "reproducible native launch service build disagrees" >&2
    exit 1
fi
mv "$native_launch_first" "$native_launch"
rm -f "$native_launch_second"
"$helper" --help >/dev/null
"$admission" --help >/dev/null
"$native_launch" --help >/dev/null
file "$plugin" | grep -Eq 'shared object|dynamically linked shared library' || {
    echo "SPANK artifact is not a shared library" >&2
    exit 1
}
{
    echo "schema=ambit.distributed-slurm-launch-spank-build/v0.3"
    echo "build_label=$build_label"
    echo "source_sha256=$(sha256sum "$source" | cut -d ' ' -f 1)"
    echo "spank_header_sha256=$(sha256sum "$header" | cut -d ' ' -f 1)"
    echo "slurm_header_sha256=$(sha256sum "$slurm_header" | cut -d ' ' -f 1)"
    echo "plugin_sha256=$(sha256sum "$plugin" | cut -d ' ' -f 1)"
    echo "helper_sha256=$(sha256sum "$helper" | cut -d ' ' -f 1)"
    echo "admission_sha256=$(sha256sum "$admission" | cut -d ' ' -f 1)"
    echo "native_launch_sha256=$(sha256sum "$native_launch" | cut -d ' ' -f 1)"
    echo "python_sha256=$(sha256sum "$python" | cut -d ' ' -f 1)"
    echo "cc_version=$($cc_command --version | sed -n '1p')"
} >"$provenance"
chmod 0555 "$plugin"
chmod 0555 "$helper"
chmod 0555 "$admission"
chmod 0555 "$native_launch"
chmod 0444 "$provenance"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM

echo "prepared=$destination"
sha256sum "$destination"/*
