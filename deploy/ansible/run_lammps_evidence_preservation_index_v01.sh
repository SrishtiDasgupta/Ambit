#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 2 ]]; then
    echo "usage: run_lammps_evidence_preservation_index_v01.sh INDEX_ID VARS_FILE" >&2
    exit 2
fi
index_id="$1"
vars_file="$2"
if [[ ! "$index_id" =~ ^lammps-evidence-preservation-index-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid preservation index ID: $index_id" >&2; exit 2
fi
if [[ "$vars_file" != /* || ! -f "$vars_file" || -L "$vars_file" ]]; then
    echo "vars file must be an absolute regular non-symlink file" >&2; exit 2
fi
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
root="$(cd -- "$script_dir/../.." && pwd -P)"
sha256() { shasum -a 256 "$1" | awk '{print $1}'; }
AMBIT_ANSIBLE_LIMIT="white-lion-node3"; export AMBIT_ANSIBLE_LIMIT
exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_evidence_preservation_index_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_preservation_index_id=$index_id" \
    -e "ambit_lammps_preservation_index_implementation_sha256=$(sha256 "$root/src/ambit/lammps_evidence_preservation_index.py")" \
    -e "ambit_lammps_preservation_index_cli_sha256=$(sha256 "$root/src/ambit/lammps_evidence_preservation_index_cli.py")" \
    -e "ambit_lammps_preservation_index_binding_sha256=$(sha256 "$root/src/ambit/lammps_controller_evidence_binding.py")" \
    -e "ambit_lammps_preservation_index_verifier_sha256=$(sha256 "$root/src/ambit/production_evidence_preservation.py")"
