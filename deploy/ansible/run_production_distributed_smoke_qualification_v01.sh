#!/bin/sh
set -eu

usage() {
    echo "usage: $0 PROFILE PKI_VARIABLES JOB_ID" >&2
}

if [ "$#" -ne 3 ]; then
    usage
    exit 2
fi

profile=$1
pki_variables=$2
job_id=$3

validate_frozen_file() {
    label=$1
    value=$2
    message=$3

    case "$value" in
        /*) ;;
        *) echo "$message" >&2; exit 2 ;;
    esac
    if [ ! -f "$value" ] || [ -L "$value" ] || [ ! -r "$value" ]; then
        echo "$message" >&2
        exit 2
    fi
    case "$value" in
        *[!A-Za-z0-9_./:-]*|*/../*|*/..|*//*|/)
            echo "$message" >&2
            exit 2
            ;;
    esac
    : "$label"
}

validate_frozen_file \
    PROFILE \
    "$profile" \
    "PROFILE must be an absolute readable regular non-symlink file"
validate_frozen_file \
    PKI_VARIABLES \
    "$pki_variables" \
    "PKI_VARIABLES must be an absolute readable regular non-symlink file"

case "$job_id" in
    ""|*[!0-9]*|0|0*)
        echo "JOB_ID must be a positive decimal Slurm job ID" >&2
        exit 2
        ;;
esac

script_directory=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
wrapper="$script_directory/run_white_lion_ansible.sh"
playbook="$script_directory/production_distributed_smoke_qualification_v01.yml"

if [ ! -f "$wrapper" ] || [ -L "$wrapper" ] || [ ! -x "$wrapper" ]; then
    echo "approved White Lion Ansible wrapper is unavailable or unsafe" >&2
    exit 1
fi
if [ ! -f "$playbook" ] || [ -L "$playbook" ] || [ ! -r "$playbook" ]; then
    echo "distributed smoke qualification playbook is unavailable or unsafe" >&2
    exit 1
fi

AMBIT_ANSIBLE_LIMIT="white-lion-node1,white-lion-node2" \
    "$wrapper" \
    "$playbook" \
    -e "@$profile" \
    -e "@$pki_variables" \
    -e "ambit_distributed_smoke_job_id=$job_id"
