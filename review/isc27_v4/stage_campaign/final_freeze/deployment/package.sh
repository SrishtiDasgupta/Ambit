#!/bin/bash
set -euo pipefail
revision=$(git rev-parse --verify "${1:?integrated revision required}^{commit}")
d=review/isc27_v4/stage_campaign/final_freeze/deployment
package="$PWD/temp/final-freeze-$revision/source.tar.gz"
mkdir -p "$(dirname "$package")"
git archive --format=tar.gz -o "$package" "$revision" src/__init__.py src/ambit \
    review/isc27_v4/stage_campaign/option_b/projects/{noaa,lammps,gr4j}/README.md \
    review/isc27_v4/stage_campaign/option_b/{noaa,lammps,gr4j}/pins.json \
    review/isc27_v4/stage_campaign/option_b/verification/previous.dly
sha=$(shasum -a 256 "$package" | cut -d' ' -f1)
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/package.yml" \
    -e source_revision="$revision" -e source_archive="$package" -e source_sha="$sha"
