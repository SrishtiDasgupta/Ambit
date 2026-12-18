#!/bin/bash
# Called once when Ansible exits. All files are offline derivatives.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$repo"
d=review/isc27_v4/offline_dec18
h=review/isc27_v4/delegation_suite/window_h
py=/opt/homebrew/bin/python3.11
pub() {
    local msg=$1
    shift
    git add -f -- "$@"
    git commit --only -m "$msg" -- "$@"
    git push private HEAD:isc27-v4-scenarios
}
"$py" -B "$d/summarize_ablation.py" temp/offline-dec18/outputs.tgz temp/offline-dec18/projection-outputs.tgz
pub "Report ten-condition source ablations against the 120 frozen scripted units" "$d/ablation-results" "$d/masked_reader.py" "$d/summarize_ablation.py" "$d/plan.json" "$d/replay.yml" "$d/projection-replay.yml" "$d/reader-interventions.md"
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh "$d/loss.yml"
"$py" -B "$d/summarize_loss.py" temp/offline-dec18/loss-results.json.gz
pub "Report five isolated loss injections with per-operation impact and witnessed errors" "$d/loss-results" "$d/loss-plan.json" "$d/loss.yml" "$d/loss.py" "$d/summarize_loss.py"
"$py" -B -c 'import json,sys; assert not [r for r in json.load(open(sys.argv[1])) if "error" in r], "loss replay error: see pushed report"' "$d/loss-results/summary.json"
shasum -a 256 -c "$h/freeze.sha256"
"$py" -B "$h/align_qualification.py" "$h/results/aligned-qualification"
pub "Align H with the main exporter and scorer and replay both closed qualification arms" "$h/results/aligned-qualification" "$h/EXPORT-AUDIT.md" "$h/README.md" "$h/align_qualification.py" "$h/common_report.py" "$h/test_common_report.py" "$h/score.py" "$h/run.py" "$h/finish_approved.sh" "$h/freeze.sha256" "$d/h_sweep.py"
# The previous Python parent was held before scoring. The lock and capture
# subprocess must already be released before its launch service is retired.
"$py" -B - <<'PY'
import json,os,signal,subprocess
from pathlib import Path
assert not (Path.home()/'.local/state/ambit-white-lion-gate/owner.json').exists()
pid=77412
cmd=subprocess.check_output(['ps','-p',str(pid),'-o','state=,command='],text=True).strip()
if not cmd.startswith('T') or not cmd.endswith('/window_h/run.py --repetitions-only'):
    raise RuntimeError('previous H controller identity or hold differs')
os.kill(pid,signal.SIGTERM)
os.kill(pid,signal.SIGCONT)
PY
launchctl bootout "gui/$(id -u)/org.ambit.container-window-h"
launchctl bootstrap "gui/$(id -u)" "$repo/temp/container-window-h-aligned.plist"
"$py" -B "$d/denominators.py"
pub "Report same-population LAMMPS post-return and direct-srun denominators for each view" "$d/denominators.py" "$d/mechanisms" "$d/finish.sh"
