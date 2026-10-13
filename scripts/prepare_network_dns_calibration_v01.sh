#!/bin/sh
set -eu
umask 077

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project_root=$(dirname -- "$script_directory")
source_directory="$project_root/src/ambit/sensors/network"
cgroup_source="$project_root/src/ambit/sensors/process_lifecycle/calibration_cgroup_id_v01.c"
[ "$#" -le 1 ] || {
  echo "usage: prepare_network_dns_calibration_v01.sh [BUILD_LABEL]" >&2
  exit 2
}
label="${1:-v01}"
case "$label" in
  ""|*[!A-Za-z0-9._-]*) echo "invalid BUILD_LABEL" >&2; exit 2 ;;
esac
destination="$project_root/build/network-dns-calibration-$label"
vmlinux_header="${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"
[ "$(uname -s)" = Linux ] || { echo "Linux is required" >&2; exit 1; }
[ -f "$vmlinux_header" ] && [ ! -L "$vmlinux_header" ] || {
  echo "unsafe vmlinux header" >&2
  exit 1
}
[ ! -e "$destination" ] || {
  echo "refusing to replace existing staging directory: $destination" >&2
  exit 1
}
pkg-config --exists libbpf
mkdir -p "$project_root/build"
temporary=$(mktemp -d "$project_root/build/.network-dns-calibration.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT HUP INT TERM
ln -s "$vmlinux_header" "$temporary/vmlinux.h"

clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wall -Werror \
  -fdebug-prefix-map="$temporary"=/ambit/build \
  -fdebug-prefix-map="$project_root"=/ambit/source \
  -I "$temporary" -I "$source_directory" \
  -c "$source_directory/network_dns_calibration_v01.bpf.c" \
  -o "$temporary/network_dns_calibration_v01.bpf.o"

flags=$(pkg-config --cflags --libs libbpf)
# shellcheck disable=SC2086
cc -std=c11 -Wall -Wextra -Werror -pedantic \
  -fdebug-prefix-map="$project_root"=/ambit/source \
  -I "$source_directory" \
  "$source_directory/network_dns_calibration_collector_v01.c" \
  -o "$temporary/ambit-network-dns-calibration-collector-v01" $flags

cc -std=c11 -Wall -Wextra -Werror -pedantic \
  -fdebug-prefix-map="$project_root"=/ambit/source \
  "$cgroup_source" -o "$temporary/ambit-network-cgroup-id-v01"

(
  cd "$project_root"
  sha256sum \
    src/ambit/network_dns_calibration_linux_v01.py \
    src/ambit/network_dns_calibration_linux_v01_cli.py \
    src/ambit/network_dns_calibration_campaign.py \
    src/ambit/network_dns_calibration_campaign_cli.py \
    src/ambit/network_dns_calibration_workload_v01.py \
    src/ambit/network_dns_calibration_capture.py \
    src/ambit/network_dns_packet_projection.py \
    src/ambit/network_sensor_qualification_validator.py \
    src/ambit/schemas/network_sensor_qualification.py \
    src/ambit/schemas/network_sensor_records.py \
    src/ambit/storage/json_network_sensor_qualification.py \
    src/ambit/storage/jsonl_network_sensor_records.py \
    > "$temporary/runtime-source-SHA256SUMS"
)

{
  echo "schema=ambit.network-dns-calibration-build/v0.1"
  echo "build_label=$label"
  echo "vmlinux_header_sha256=$(sha256sum "$vmlinux_header" | cut -d ' ' -f 1)"
  echo "abi_source_sha256=$(sha256sum "$source_directory/network_dns_calibration_abi_v01.h" | cut -d ' ' -f 1)"
  echo "bpf_source_sha256=$(sha256sum "$source_directory/network_dns_calibration_v01.bpf.c" | cut -d ' ' -f 1)"
  echo "collector_source_sha256=$(sha256sum "$source_directory/network_dns_calibration_collector_v01.c" | cut -d ' ' -f 1)"
  echo "packet_projection_sha256=$(sha256sum "$project_root/src/ambit/network_dns_packet_projection.py" | cut -d ' ' -f 1)"
  echo "capture_projection_sha256=$(sha256sum "$project_root/src/ambit/network_dns_calibration_capture.py" | cut -d ' ' -f 1)"
  echo "executor_sha256=$(sha256sum "$project_root/src/ambit/network_dns_calibration_linux_v01.py" | cut -d ' ' -f 1)"
  echo "campaign_verifier_sha256=$(sha256sum "$project_root/src/ambit/network_dns_calibration_campaign.py" | cut -d ' ' -f 1)"
  echo "workload_sha256=$(sha256sum "$project_root/src/ambit/network_dns_calibration_workload_v01.py" | cut -d ' ' -f 1)"
  echo "cgroup_source_sha256=$(sha256sum "$cgroup_source" | cut -d ' ' -f 1)"
  echo "bpf_object_sha256=$(sha256sum "$temporary/network_dns_calibration_v01.bpf.o" | cut -d ' ' -f 1)"
  echo "collector_sha256=$(sha256sum "$temporary/ambit-network-dns-calibration-collector-v01" | cut -d ' ' -f 1)"
  echo "cgroup_probe_sha256=$(sha256sum "$temporary/ambit-network-cgroup-id-v01" | cut -d ' ' -f 1)"
  echo "runtime_source_manifest_sha256=$(sha256sum "$temporary/runtime-source-SHA256SUMS" | cut -d ' ' -f 1)"
  echo "libbpf_version=$(pkg-config --modversion libbpf)"
  echo "clang_version=$(clang --version | sed -n '1p')"
  echo "cc_version=$(cc --version | sed -n '1p')"
} > "$temporary/build-provenance.txt"

rm "$temporary/vmlinux.h"
chmod 0555 "$temporary/ambit-network-dns-calibration-collector-v01"
chmod 0555 "$temporary/ambit-network-cgroup-id-v01"
chmod 0444 "$temporary/network_dns_calibration_v01.bpf.o" \
  "$temporary/build-provenance.txt" \
  "$temporary/runtime-source-SHA256SUMS"
mv "$temporary" "$destination"
trap - EXIT HUP INT TERM
echo "prepared=$destination"
sha256sum "$destination"/*
