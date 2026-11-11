#!/bin/sh
set -eu
umask 077
script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
label=${1:?usage: prepare_scheduler_message_boundary_diagnostic_v01.sh BUILD_LABEL}
[ "$#" -eq 1 ] || exit 2
case "$label" in ''|*[!A-Za-z0-9._-]*) echo 'unsafe label' >&2; exit 2;; esac
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || exit 2
header=${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name a regular vmlinux.h}
[ -f "$header" ] && [ -s "$header" ] && [ ! -L "$header" ] || {
  echo 'AMBIT_VMLINUX_H must be a nonempty regular non-symlink file' >&2
  exit 2
}
pkg-config --exists libbpf openssl
source_directory="$project_root/src/ambit/sensors/scheduler_diagnostic"
destination="$project_root/build/scheduler-message-boundary-$label"
[ ! -e "$destination" ] || { echo 'destination already exists' >&2; exit 2; }
mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.scheduler-message-boundary.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
cp "$header" "$temporary/vmlinux.h"
clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Wextra -Werror \
  "-fdebug-prefix-map=$temporary=/build/ambit-scheduler-diagnostic" \
  "-fdebug-prefix-map=$project_root=/src/ambit" \
  -I "$temporary" -I "$source_directory" \
  -c "$source_directory/message_boundary.bpf.c" -o "$temporary/message-boundary.bpf.o"
flags=$(pkg-config --cflags --libs libbpf openssl)
# pkg-config returns compiler/linker arguments, intentionally split here.
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  "-fdebug-prefix-map=$project_root=/src/ambit" -I "$source_directory" \
  "$source_directory/message_boundary.c" -o "$temporary/ambit-scheduler-message-boundary" $flags
"$temporary/ambit-scheduler-message-boundary" --self-test
(
  cd "$project_root"
  sha256sum src/ambit/sensors/scheduler_diagnostic/message_boundary.h \
    src/ambit/sensors/scheduler_diagnostic/message_boundary.bpf.c \
    src/ambit/sensors/scheduler_diagnostic/message_boundary.c \
    scripts/prepare_scheduler_message_boundary_diagnostic_v01.sh
) > "$temporary/runtime-source-SHA256SUMS"
{
  echo 'schema=ambit.scheduler-message-boundary-build/v0.1'
  echo 'admission=diagnostic-only'
  echo "vmlinux_sha256=$(sha256sum "$header" | cut -d ' ' -f 1)"
  echo "libbpf_version=$(pkg-config --modversion libbpf)"
  echo "openssl_version=$(pkg-config --modversion openssl)"
  echo "clang_version=$(clang --version | sed -n '1p')"
  echo "cc_version=$(cc --version | sed -n '1p')"
  echo "collector_sha256=$(sha256sum "$temporary/ambit-scheduler-message-boundary" | cut -d ' ' -f 1)"
  echo "bpf_sha256=$(sha256sum "$temporary/message-boundary.bpf.o" | cut -d ' ' -f 1)"
  echo "sources_sha256=$(sha256sum "$temporary/runtime-source-SHA256SUMS" | cut -d ' ' -f 1)"
} > "$temporary/build-provenance.txt"
rm "$temporary/vmlinux.h"
chmod 0555 "$temporary/ambit-scheduler-message-boundary"
chmod 0444 "$temporary/message-boundary.bpf.o" "$temporary/runtime-source-SHA256SUMS" "$temporary/build-provenance.txt"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
echo "prepared=$destination"
sha256sum "$destination"/*
