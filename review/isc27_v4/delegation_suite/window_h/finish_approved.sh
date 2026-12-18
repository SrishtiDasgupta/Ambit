#!/bin/bash
# Finish the original captured arm, then dispatch later arms one by one.
set -euo pipefail
h=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$h/../../../.." && pwd)
cd "$repo"
py=/opt/homebrew/bin/python3.11
"$py" -Bu "$h/run.py" --finish-first-capture
"$py" -B review/isc27_v4/offline_dec18/h_sweep.py
git add -f -- review/isc27_v4/offline_dec18/h-results
git commit --only -m "Publish measured H sensitivity after five closed repetitions" -- review/isc27_v4/offline_dec18/h-results
git push private HEAD:isc27-v4-scenarios
