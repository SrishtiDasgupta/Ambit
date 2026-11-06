#!/bin/sh
set -eu

umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
if [ "$#" -gt 1 ]; then
    echo "usage: prepare_trusted_executable_fanotify_v01.sh [BUILD_LABEL]" >&2
    exit 2
fi
build_label="${1:-v01}"
case "$build_label" in
    ""|*[!A-Za-z0-9._-]*)
        echo "BUILD_LABEL must contain only letters, digits, dot, underscore, or hyphen" >&2
        exit 2
        ;;
esac
python="${AMBIT_PYTHON:-/usr/bin/python3.10}"
destination="$project_root/build/trusted-executable-fanotify-$build_label"

if [ "$(uname -s)" != "Linux" ]; then
    echo "trusted executable fanotify preparation requires Linux" >&2
    exit 1
fi
for command_name in cmp mktemp sha256sum; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        echo "required command is unavailable: $command_name" >&2
        exit 1
    fi
done
if [ ! -x "$python" ] || [ -L "$python" ]; then
    echo "AMBIT_PYTHON must name an executable regular non-symlink file" >&2
    exit 1
fi
if [ -e "$destination" ]; then
    echo "refusing to replace existing staging directory: $destination" >&2
    exit 1
fi

mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.trusted-executable-fanotify.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
first="$temporary/first.pyz"
second="$temporary/second.pyz"
artifact="$temporary/ambit-trusted-executable-fanotify-v01.pyz"
provenance="$temporary/build-provenance.txt"

(
    cd "$project_root"
    "$python" -m src.ambit.trusted_executable_fanotify_zipapp \
        --repository-root "$project_root" --output "$first" >/dev/null
    "$python" -m src.ambit.trusted_executable_fanotify_zipapp \
        --repository-root "$project_root" --output "$second" >/dev/null
)
if ! cmp -s "$first" "$second"; then
    echo "reproducible executable-handoff build disagrees" >&2
    exit 1
fi
mv "$first" "$artifact"
rm -f "$second"
"$artifact" --help >/dev/null
{
    echo "schema=ambit.trusted-executable-fanotify-build/v0.1"
    echo "build_label=$build_label"
    echo "python_sha256=$(sha256sum "$python" | cut -d ' ' -f 1)"
    echo "artifact_sha256=$(sha256sum "$artifact" | cut -d ' ' -f 1)"
} >"$provenance"
chmod 0555 "$artifact"
chmod 0444 "$provenance"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM

echo "prepared=$destination"
sha256sum "$destination"/*
