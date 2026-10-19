#!/usr/bin/env bash
# Execute one seven-channel qualification from immutable Ansible profiles.
# Profiles deliberately carry all pinned identities; this dispatcher supplies
# no implicit defaults beyond the trusted White Lion Ansible launcher.
set -euo pipefail

if [[ "$#" -lt 1 ]]; then
    echo "usage: run_production_seven_channel_qualification_v01.sh PROFILE.yml [PROFILE.yml ...]" >&2
    exit 2
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
extra_vars=()
for profile in "$@"; do
    if [[ ! -f "$profile" || -L "$profile" ]]; then
        echo "seven-channel profile must be a regular non-symlink file: $profile" >&2
        exit 2
    fi
    if [[ "$profile" != /* ]]; then
        profile="$(cd -- "$(dirname -- "$profile")" && pwd -P)/$(basename -- "$profile")"
    fi
    extra_vars+=(-e "@$profile")
done

exec "$script_dir/run_white_lion_ansible.sh" \
    "$script_dir/production_seven_channel_qualification_v01.yml" \
    "${extra_vars[@]}"
