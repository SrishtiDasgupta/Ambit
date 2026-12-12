#!/bin/bash
set -euo pipefail
live=review/isc27_v4/stage_campaign/final_freeze/ownership/live
e2e="$live/../../e2e"
case "${1:-original}" in
original) export AMBIT_E2E_TAG=$(cat "$live/tag");;
shared) export AMBIT_E2E_TAG=$(cat "$live/shared-tag");;
*) exit 2;;
esac
export AMBIT_E2E_FIXTURE=../ownership/live/fixture
export AMBIT_QUALIFICATION_CLOSURE_ROOT=/nfshome/ambit-final-releases/ccc6ccb3ca299174416321fca2d3a8530fc70d84
for phase in preflight capture accounting close; do
    echo "$phase"
    bash "$e2e/run.sh" "$phase"
done
