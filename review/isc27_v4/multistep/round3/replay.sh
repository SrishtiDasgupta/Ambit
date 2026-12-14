#!/bin/bash
set -euo pipefail
d=review/isc27_v4/multistep/round3
mkdir -p temp/multi-r3-replay
for slot in h-v4-lammps-81 h-v4-gr4j-81 h-v4-gr4j-82 h-v4-lammps-82; do
 AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/export.yml" -e slot="$slot" -e output="$PWD/temp/multi-r3-replay/$slot.b64" > "temp/multi-r3-replay/$slot.log" 2>&1
done
