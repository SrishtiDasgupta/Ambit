#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_controller_scheduler_gateway_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
staging_directory="$project_root/build/controller-scheduler-gateway-$build_label"
python="${AMBIT_PYTHON:-/usr/bin/python3.10}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "controller scheduler gateway preparation requires Linux" >&2
    exit 1
fi
for command_name in cmp find mktemp sha256sum sort xargs; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "required command is unavailable: $command_name" >&2
        exit 1
    fi
done
if [ ! -x "$python" ] || [ -L "$python" ]; then
    echo "AMBIT_PYTHON must name an executable regular non-symlink file" >&2
    exit 1
fi
if [ -e "$staging_directory" ]; then
    echo "refusing to replace existing staging directory: $staging_directory" >&2
    exit 1
fi

mkdir -p "$project_root/build"
temporary_directory=$(mktemp -d "$project_root/build/.controller-scheduler-gateway.XXXXXX")
trap 'rm -rf -- "$temporary_directory"' EXIT HUP INT TERM
first="$temporary_directory/first.pyz"
second="$temporary_directory/second.pyz"
gateway="$temporary_directory/ambit-controller-scheduler-operation-v01.pyz"
normalizer="$temporary_directory/controller_scheduler_operation_normalizer.py"
source_manifest="$temporary_directory/runtime-source-SHA256SUMS"
provenance="$temporary_directory/build-provenance.txt"

(
    cd "$project_root"
    "$python" -m src.ambit.controller_scheduler_operation_zipapp \
        --repository-root "$project_root" --output "$first" >/dev/null
    "$python" -m src.ambit.controller_scheduler_operation_zipapp \
        --repository-root "$project_root" --output "$second" >/dev/null
)
if ! cmp -s "$first" "$second"; then
    echo "reproducible gateway build disagrees" >&2
    exit 1
fi
mv "$first" "$gateway"
rm "$second"
cp "$project_root/src/ambit/controller_scheduler_operation_normalizer.py" "$normalizer"

(
    cd "$project_root"
    find \
        src/ambit/controller_scheduler_operation_cli.py \
        src/ambit/controller_scheduler_operation_linux.py \
        src/ambit/controller_scheduler_operation_normalizer.py \
        src/ambit/controller_scheduler_operation_recovery.py \
        src/ambit/controller_scheduler_operation_zipapp.py \
        src/ambit/identifiers.py \
        src/ambit/schemas/binding_records.py \
        src/ambit/schemas/canonical_records.py \
        src/ambit/schemas/controller_scheduler_operation.py \
        src/ambit/schemas/controller_scheduler_operation_recovery.py \
        src/ambit/schemas/operation_records.py \
        src/ambit/schemas/run_artifacts.py \
        src/ambit/schemas/runtime_relationship_records.py \
        src/ambit/schemas/sensor_health_records.py \
        src/ambit/schemas/state_change_records.py \
        src/ambit/storage/json_controller_scheduler_operation.py \
        src/ambit/storage/json_controller_scheduler_operation_recovery.py \
        src/ambit/storage/jsonl_canonical_records.py \
        -type f -print0 | sort -z | xargs -0 sha256sum
) >"$source_manifest"

"$gateway" --help >/dev/null
{
    echo "schema=ambit.controller-scheduler-gateway-build/v0.1"
    echo "build_label=$build_label"
    echo "python_sha256=$(sha256sum "$python" | cut -d ' ' -f 1)"
    echo "gateway_sha256=$(sha256sum "$gateway" | cut -d ' ' -f 1)"
    echo "normalizer_sha256=$(sha256sum "$normalizer" | cut -d ' ' -f 1)"
    echo "runtime_source_manifest_sha256=$(sha256sum "$source_manifest" | cut -d ' ' -f 1)"
} >"$provenance"

chmod 0555 "$gateway"
chmod 0444 "$normalizer" "$source_manifest" "$provenance"
mv "$temporary_directory" "$staging_directory"
trap - EXIT HUP INT TERM

echo "prepared=$staging_directory"
sha256sum "$staging_directory"/*
