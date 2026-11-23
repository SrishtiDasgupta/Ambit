#!/usr/bin/env bash
set -euo pipefail
umask 077
plays=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$plays/../.." && pwd)
plan="$root/temp/noaa-hermes-first-block-001.json"
stage=obs-stage-20261121-worker-profiles-001
[[ $# == 0 && -f "$plan" && -n ${AMBIT_HERMES_PYTHON:-} ]]
pin=$(shasum -a 256 "$plan" | cut -d' ' -f1)
demo=$(jq -er '.demonstration_run_id' "$plan")
[[ $demo =~ ^ambit-worker-profiles-noaa-ha[0-9]{3}$ ]]
previous="obs-live-${demo#ambit-}"
jq -e '.schema == "ambit.hermes-noaa-first-block/v0.1" and
        [.assignments[].profile] == ["A","B","D","C"] and
        ([.assignments[].run_id] | unique | length) == 4' "$plan" >/dev/null
for run in $(jq -r '.assignments[].run_id' "$plan"); do
    [[ $run =~ ^ambit-worker-profiles-noaa-ha[0-9]{3}$ ]]
    trial="$root/temp/$run"
    bundle="$trial/bundle.json"
    jq -e --arg pin "$pin" --arg run "$run" '.campaign_plan_sha256==$pin and .run_id==$run' "$bundle" >/dev/null
    bundle_pin=$(shasum -a 256 "$bundle" | cut -d' ' -f1)
    if [[ -s "$trial/qualification.json" ]]; then
        jq -e --arg pin "$bundle_pin" '.passed and .bundle_sha256==$pin' "$trial/qualification.json" >/dev/null
    else
        # The qualification driver refuses a partially started assignment.
        # Preserve that slot and its receipts for reconciliation.
        AMBIT_HERMES_BUNDLE_PIN="$bundle_pin" bash "$plays/run_hermes_qualification_v01.sh" "$run" "$stage" "$previous"
    fi
    previous="obs-live-${run#ambit-}"
done
