#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_trusted_executable_authority_qualification_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL contains an unsafe character" >&2
        exit 2
        ;;
esac
destination="$project_root/build/trusted-executable-authority-qualification-$build_label"
if [ "$(uname -s)" != "Linux" ]; then
    echo "trusted executable-authority qualification preparation requires Linux" >&2
    exit 1
fi
for command_name in cc mktemp sha256sum; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "required command is unavailable: $command_name" >&2
        exit 1
    }
done
if [ -e "$destination" ]; then
    echo "refusing to replace existing build: $destination" >&2
    exit 1
fi

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.trusted-executable-authority-qualification.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
qualifier="$temporary/ambit-trusted-executable-authority-qualification-v01.pyz"
workload="$temporary/ambit-trusted-executable-authority-qualification-workload-v01"
provenance="$temporary/build-provenance.txt"

(
    cd "$project_root"
    python3 -m src.ambit.trusted_executable_authority_qualification_zipapp \
        --repository-root "$project_root" \
        --output "$qualifier"
)
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -pthread \
    "$project_root/src/ambit/sensors/process_lifecycle/trusted_executable_authority_qualification_workload_v01.c" \
    -o "$workload"

{
    echo "schema=ambit.trusted-executable-authority-qualification-build/v0.1"
    echo "build_label=$build_label"
    echo "qualifier_sha256=$(sha256sum "$qualifier" | cut -d ' ' -f 1)"
    echo "workload_sha256=$(sha256sum "$workload" | cut -d ' ' -f 1)"
    echo "cc_version=$(cc --version | sed -n '1p')"
} >"$provenance"
chmod 0555 "$qualifier" "$workload"
chmod 0444 "$provenance"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM

echo "prepared=$destination"
sha256sum "$destination"/*
