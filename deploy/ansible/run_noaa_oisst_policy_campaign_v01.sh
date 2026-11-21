#!/usr/bin/env bash
set -euo pipefail
umask 077

if (( $# != 1 )) || [[ ! $1 =~ ^policy-agent-[a-z0-9-]{1,16}$ ]]; then
    echo 'usage: run_noaa_oisst_policy_campaign_v01.sh QUALIFICATION_LABEL' >&2
    exit 2
fi
qualification=$1
playbooks=$(cd "$(dirname "$0")" && pwd)
repository=$(cd "$playbooks/../.." && pwd)
cd "$repository"
python=./.venv/bin/python
qualification_receipt="temp/ambit-oisst-$qualification/policy-qualification.json"
"$python" -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["qualification_passed"] is True else 1)' \
    "$qualification_receipt"

stamp=$(date -u +%m%dt%H%M%Sz)
destination="temp/ambit-oisst-policy-campaign-$stamp"
mkdir -m 0700 "$destination"
labels=()
for block in 1 2 3 4 5; do
    labels+=("policy-repeat-$block-$stamp")
done
"$python" - "$destination/plan.json" "$qualification" "${labels[@]}" <<'PY'
import json
import sys
from pathlib import Path
from src.ambit.noaa_oisst_controller import REPEAT_BLOCKS, SECONDS, study_cells

destination, qualification, *labels = sys.argv[1:]
if len(labels) != REPEAT_BLOCKS:
    raise ValueError('repeat count differs from the frozen study')
plan = dict(qualification=qualification, trial_deadline_seconds=SECONDS, slurm_minutes_per_submission=8,
            blocks=[dict(label=label, trials=[cell.name for cell in study_cells('repeat', block)])
                    for block, label in enumerate(labels, 1)])
with Path(destination).open('x') as stream:
    json.dump(plan, stream, indent=2)
    stream.write('\n')
PY

completed=()
previous="obs-live-oisst-$qualification"
for block in 1 2 3 4 5; do
    label=${labels[$((block - 1))]}
    printf 'NOAA repeat block %s of 5, %s\n' "$block" "$label"
    AMBIT_OISST_MODE=policy-repeat \
    AMBIT_OISST_QUALIFICATION_LABEL="$qualification" \
    AMBIT_OISST_REPEAT_BLOCK="$block" \
    AMBIT_OISST_PREVIOUS_SESSION="$previous" \
        bash "$playbooks/run_noaa_oisst_observed_v01.sh" "$label" 2>&1 | tee "$destination/block-$block.log"
    if ! bash "$playbooks/run_noaa_oisst_policy_replay_v01.sh" "$label"; then
        printf 'Replay left a reported gap for %s.\n' "$label" >&2
    fi
    completed+=("$label")
    if ! "$python" -m src.ambit.noaa_oisst_policy_report check-block "$label" "$block"; then
        "$python" -m src.ambit.noaa_oisst_policy_report campaign "${completed[@]}" --output "$destination/comparison.json"
        exit 1
    fi
    previous="obs-live-oisst-$label"
done
"$python" -m src.ambit.noaa_oisst_policy_report campaign "${completed[@]}" --output "$destination/comparison.json"
printf 'NOAA comparison report: %s/comparison.json\n' "$destination"
