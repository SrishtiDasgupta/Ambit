#!/bin/sh
set -eu
umask 077
export SOURCE_DATE_EPOCH=0

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
if [ "$#" -ne 1 ]; then
    echo "usage: prepare_slurm_observer_v01.sh BUILD_LABEL" >&2
    exit 2
fi
label=$1
case "$label" in
    ''|*[!A-Za-z0-9._-]*) echo "invalid build label" >&2; exit 2 ;;
esac
if [ "$(uname -s)" != Linux ]; then
    echo "native Slurm observer build requires Linux and installed Slurm headers" >&2
    exit 2
fi
cc_command=${AMBIT_CC:-cc}
python=${AMBIT_PYTHON:-/usr/bin/python3.10}
slurm_include=${AMBIT_SLURM_INCLUDE:-/usr/include}
sources=$project_root/src/ambit/slurm_spank
destination=$project_root/build/slurm-observer-$label
if [ -e "$destination" ] || [ -L "$destination" ]; then
    echo "refusing to replace existing staging directory: $destination" >&2
    exit 1
fi
if [ ! -x "$python" ] || [ -L "$python" ]; then
    echo "AMBIT_PYTHON must be an executable regular non-symlink file" >&2
    exit 1
fi
for header in "$slurm_include/slurm/spank.h" "$slurm_include/slurm/slurm.h"; do
    if [ ! -f "$header" ] || [ -L "$header" ]; then
        echo "native Slurm header unavailable or unsafe: $header" >&2
        exit 1
    fi
done
mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.slurm-observer.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
for source in observer_v01.c observer_notice_v01.c observer_notice_v01.h; do
    if [ ! -f "$sources/$source" ] || [ -L "$sources/$source" ]; then
        echo "observer source unavailable or unsafe: $source" >&2
        exit 1
    fi
    cp -- "$sources/$source" "$temporary/$source"
done
(cd "$temporary" && sha256sum observer_v01.c observer_notice_v01.c observer_notice_v01.h) \
    > "$temporary/runtime-source-SHA256SUMS"
sha256sum "$slurm_include/slurm/spank.h" "$slurm_include/slurm/slurm.h" \
    > "$temporary/slurm-header-SHA256SUMS"

for pass in first second; do
    "$cc_command" -std=c11 -O2 -Wall -Wextra -Werror -pedantic -fPIC -shared \
        -Wl,--build-id=none -I "$slurm_include" \
        "$temporary/observer_v01.c" "$temporary/observer_notice_v01.c" \
        -o "$temporary/$pass.so"
    (cd "$project_root" && "$python" -m src.ambit.slurm_observer_zipapp \
        --repository-root "$project_root" --output "$temporary/$pass.pyz")
done
cmp "$temporary/first.so" "$temporary/second.so"
cmp "$temporary/first.pyz" "$temporary/second.pyz"
(cd "$temporary" && sha256sum --check --strict runtime-source-SHA256SUMS)
sha256sum --check --strict "$temporary/slurm-header-SHA256SUMS"
mv "$temporary/first.so" "$temporary/ambit-slurm-observer-v01.so"
mv "$temporary/first.pyz" "$temporary/ambit-slurm-observer-v01.pyz"
rm -f -- "$temporary/second.so" "$temporary/second.pyz"
"$temporary/ambit-slurm-observer-v01.pyz" --help >/dev/null
"$python" -I -S -c 'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module("src.ambit.slurm_observer_capture",run_name="__main__")' \
    "$temporary/ambit-slurm-observer-v01.pyz" --help >/dev/null
{
    echo 'schema=ambit.slurm-observer-build/v0.1'
    echo "build_label=$label"
    echo 'selection=candidate-not-installed-not-kernel-collector-qualified'
    "$cc_command" --version
    "$python" --version
    cat "$temporary/runtime-source-SHA256SUMS" "$temporary/slurm-header-SHA256SUMS"
} > "$temporary/build-provenance.txt"
chmod 0444 "$temporary/ambit-slurm-observer-v01.so" "$temporary/build-provenance.txt"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
echo "prepared=$destination"
sha256sum "$destination/ambit-slurm-observer-v01.so" \
    "$destination/ambit-slurm-observer-v01.pyz" "$destination/build-provenance.txt"
