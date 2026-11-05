#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 10 ]]; then
    echo "usage: run_lammps_measurement_pipeline_v01.sh QUALIFICATION_ID CONTROLLER_PROFILE IMPORT_ID CANONICALIZATION_ID BINDING_ID APPLICABILITY_ID AUTHORITY_SOURCE_ID RESOURCE_AUTHORITY_ID EXECUTION_AUTHORITY_ID VARS_FILE" >&2
    exit 2
fi

qualification_id="$1"
controller_profile="$2"
import_id="$3"
canonicalization_id="$4"
binding_id="$5"
applicability_id="$6"
authority_source_id="$7"
resource_authority_id="$8"
execution_authority_id="$9"
vars_file="${10}"
resume="${AMBIT_LAMMPS_PIPELINE_RESUME:-0}"

if [[ ! "$qualification_id" =~ ^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid deterministic-controller qualification ID" >&2
    exit 2
fi
if [[ ! "$import_id" =~ ^lammps-native-evidence-import-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native import ID" >&2
    exit 2
fi
if [[ ! "$canonicalization_id" =~ ^lammps-native-stream-canonicalization-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid stream canonicalization ID" >&2
    exit 2
fi
if [[ ! "$binding_id" =~ ^lammps-native-rank-process-binding-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid rank-process binding ID" >&2
    exit 2
fi
if [[ ! "$applicability_id" =~ ^lammps-native-applicability-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native applicability ID" >&2
    exit 2
fi
if [[ ! "$authority_source_id" =~ ^lammps-native-authority-source-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native authority source ID" >&2
    exit 2
fi
if [[ ! "$resource_authority_id" =~ ^lammps-native-resource-authority-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native resource authority ID" >&2
    exit 2
fi
if [[ ! "$execution_authority_id" =~ ^lammps-native-execution-authority-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid native execution authority ID" >&2
    exit 2
fi
for source in "$controller_profile" "$vars_file"; do
    if [[ "$source" != /* || ! -f "$source" || -L "$source" ]]; then
        echo "pipeline input must be an absolute regular non-symlink file: $source" >&2
        exit 2
    fi
done
if [[ "$resume" != "0" && "$resume" != "1" ]]; then
    echo "AMBIT_LAMMPS_PIPELINE_RESUME must be 0 or 1" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd -- "$script_dir/../.." && pwd -P)"
log="$project_root/temp/${qualification_id}.pipeline.log"
if [[ -e "$log" || -L "$log" ]]; then
    if [[ "$resume" == "0" ]]; then
        echo "pipeline log already exists: $log" >&2
        exit 2
    fi
    sequence=1
    while [[ -e "$project_root/temp/${qualification_id}.pipeline-resume-$(printf '%03d' "$sequence").log" ]]; do
        sequence=$((sequence + 1))
    done
    log="$project_root/temp/${qualification_id}.pipeline-resume-$(printf '%03d' "$sequence").log"
fi
mkdir -p "$project_root/temp"

if [[ "$resume" == "0" ]]; then
    "$script_dir/run_lammps_deterministic_controller_qualification_v01.sh" \
        "$qualification_id" "$controller_profile" >"$log" 2>&1
else
    printf 'controller=explicit-resume\n' >"$log"
fi

AMBIT_ANSIBLE_LIMIT=white-lion-login \
    "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_measurement_pipeline_v01.yml" \
    -e "@$vars_file" \
    -e "ambit_lammps_pipeline_qualification_id=$qualification_id" \
    -e "ambit_lammps_pipeline_import_id=$import_id" \
    -e "ambit_lammps_pipeline_canonicalization_id=$canonicalization_id" \
    -e "ambit_lammps_pipeline_binding_id=$binding_id" \
    -e "ambit_lammps_pipeline_applicability_id=$applicability_id" \
    -e "ambit_lammps_pipeline_authority_source_id=$authority_source_id" \
    -e "ambit_lammps_pipeline_resource_authority_id=$resource_authority_id" \
    -e "ambit_lammps_pipeline_execution_authority_id=$execution_authority_id" \
    >>"$log" 2>&1 || {
        status="$?"
        echo "LAMMPS measurement pipeline failed; log=$log" >&2
        exit "$status"
    }

tail -n 40 "$log"
echo "pipeline_log=$log"
echo "verification=pass"
