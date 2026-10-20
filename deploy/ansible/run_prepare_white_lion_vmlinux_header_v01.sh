#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -lt 1 || "$#" -gt 2 ]]; then
    echo "usage: $0 EXPECTED_SHA256 [DESTINATION]" >&2
    exit 2
fi

expected_sha256="$1"
destination="${2:-/nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h}"

if [[ ! "$expected_sha256" =~ ^[0-9a-f]{64}$ ]]; then
    echo "EXPECTED_SHA256 must contain exactly 64 lowercase hexadecimal characters" >&2
    exit 2
fi
if [[ "$destination" != "/nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h" ]]; then
    echo "DESTINATION must be /nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h" >&2
    exit 2
fi

ansible_limit="${AMBIT_ANSIBLE_LIMIT:-white-lion-node3}"
if [[ "$ansible_limit" != "white-lion-node3" ]]; then
    echo "vmlinux header preparation requires AMBIT_ANSIBLE_LIMIT=white-lion-node3" >&2
    exit 2
fi
export AMBIT_ANSIBLE_LIMIT="$ansible_limit"

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/prepare_white_lion_vmlinux_header_v01.yml" \
    -e "ambit_vmlinux_expected_sha256=$expected_sha256" \
    -e "ambit_vmlinux_destination=$destination"
