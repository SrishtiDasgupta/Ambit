#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 4 ]]; then
    echo "usage: run_lammps_evidence_preservation_v01.sh KIND SOURCE_ID PRESERVATION_ID SOURCE_MANIFEST_SHA256" >&2
    exit 2
fi

kind="$1"
source_id="$2"
preservation_id="$3"
source_manifest_sha256="$4"
case "$kind" in
    lammps-task-fixture)
        source_pattern='^lammps-task-fixture-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-mpi-runtime)
        source_pattern='^lammps-mpi-runtime-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-native-lifecycle)
        source_pattern='^lammps-native-lifecycle-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-portable-verification)
        source_pattern='^lammps-portable-verification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-topology-fault)
        source_pattern='^lammps-topology-fault-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-recovery)
        source_pattern='^lammps-recovery-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-deterministic-controller)
        source_pattern='^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-controller-authority-negative)
        source_pattern='^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-controller-concurrency)
        source_pattern='^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-deterministic-controller-record)
        source_pattern='^lammps-deterministic-controller-qualification-[0-9]{8}-[0-9]{3}-(nominal|fault|concurrency-[ab])-controller$'
        ;;
    lammps-agent-controller)
        source_pattern='^lammps-agent-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-agent-controller-interruption)
        source_pattern='^lammps-agent-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-agent-controller-concurrency)
        source_pattern='^lammps-agent-controller-qualification-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-agent-controller-record)
        source_pattern='^lammps-agent-controller-qualification-[0-9]{8}-[0-9]{3}-(controller|concurrency-[ab]-controller)$'
        ;;
    lammps-native-authority-source)
        source_pattern='^lammps-native-authority-source-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-native-stream-canonicalization)
        source_pattern='^lammps-native-stream-canonicalization-[0-9]{8}-[0-9]{3}$'
        ;;
    lammps-native-rank-process-binding)
        source_pattern='^lammps-native-rank-process-binding-[0-9]{8}-[0-9]{3}$'
        ;;
    *)
        echo "unsupported LAMMPS evidence kind: $kind" >&2
        exit 2
        ;;
esac
if [[ ! "$source_id" =~ $source_pattern ]]; then
    echo "invalid LAMMPS source ID for $kind: $source_id" >&2
    exit 2
fi
if [[ ! "$preservation_id" =~ ^[a-z0-9][a-z0-9._-]{0,127}$ ]]; then
    echo "invalid LAMMPS preservation ID: $preservation_id" >&2
    exit 2
fi
if [[ ! "$source_manifest_sha256" =~ ^[0-9a-f]{64}$ ]]; then
    echo "invalid source manifest SHA-256: $source_manifest_sha256" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
evidence_root=/nfshome/user_srishti/ambit-private-evidence
source="$evidence_root/$source_id"
root="$evidence_root/$preservation_id"
runtime_zipapp=/nfshome/user_srishti/Ambit/Ambit/build/production-seven-channel-20261102-lammps-controller-binding-002/ambit-production-seven-channel-v01.pyz
python_sha256=a2f33a6e006989270f4340528eb61f8f97366e00a5d1b602ac8672ea44fc56ae
runtime_zipapp_sha256=97478c6c050cecaf40381d39398a21d7a347db2554aae49fb6d2ceb4eb7fd73e

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/lammps_evidence_preservation_v01.yml" \
    -e "ambit_lammps_preservation_kind=$kind" \
    -e "ambit_lammps_preservation_source=$source" \
    -e "ambit_lammps_preservation_root=$root" \
    -e "ambit_lammps_preservation_id=$preservation_id" \
    -e "ambit_lammps_preservation_source_manifest_sha256=$source_manifest_sha256" \
    -e "ambit_lammps_preservation_python_sha256=$python_sha256" \
    -e "ambit_lammps_preservation_runtime_zipapp=$runtime_zipapp" \
    -e "ambit_lammps_preservation_runtime_zipapp_sha256=$runtime_zipapp_sha256"
