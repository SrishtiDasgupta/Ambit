"""Release manifest for operator-controlled collection, adapters and view reader."""
from pathlib import Path
import hashlib
import json
from suite import scope

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[3]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def manifest():
    local=sorted(p for p in HERE.iterdir() if p.suffix in ('.py','.sh','.yml','.c') and not p.name.startswith('test_'))
    pinned=[REPO/p for p in (
        'deploy/ansible/isc_campaign_shell_control.yml','deploy/ansible/isc_campaign_shell_export.yml',
        'deploy/ansible/isc_f23_prolog_config.yml','deploy/ansible/isc_f23_prolog_receipts.yml',
        'deploy/ansible/campaign_storage_preflight.yml','deploy/ansible/isc_campaign_proxy_evidence.yml',
        'review/isc27_v4/stage_campaign/final_freeze/deployment/storage-footprint.json',
        'review/isc27_v4/stage_campaign/final_freeze/deployment/capture.json',
        'review/isc27_v4/stage_campaign/final_freeze/e2e/claim.yml',
        'review/isc27_v4/stage_campaign/final_freeze/e2e/fixture.yml',
        'review/isc27_v4/stage_campaign/final_freeze/e2e/accounting.yml',
        'review/isc27_v4/stage_campaign/final_freeze/e2e/assemble.yml',
        'review/isc27_v4/stage_campaign/final_freeze/e2e/replay.yml',
        'review/isc27_v4/stage_campaign/final_freeze/deployment/receiver.yml',
        'review/isc27_v4/stage_campaign/final_freeze/deployment/reader.py',
        'review/isc27_v4/stage_campaign/round1/handoff/journal.yml',
        'review/isc27_v4/delegation_suite/readiness/watchdog.yml',
        'review/isc27_v4/delegation_suite/readiness/custody.py','review/isc27_v4/delegation_suite/readiness/custody.yml',
        'src/ambit/isc_campaign_trial_lifecycle.py','src/ambit/isc_campaign_shell_site.py','src/ambit/isc_campaign_shell_control.py','src/ambit/isc_campaign_call_witness.py',
        'review/isc27_v4/delegation_suite/final/worker-lifetime.json','src/ambit/isc_worker_lifetime.py','src/ambit/isc_scope_e1_live.py',
        'src/ambit/isc_scope_s1_live.py','src/ambit/isc_campaign_shell_receipts.py','src/ambit/isc_f23_prolog_controls.py',
        'src/ambit/slurm_25_05_options.json','src/ambit/slurm_launcher_options.py',
        'review/isc27_v4/reconciliation/capture-overlay.json',
        'review/isc27_v4/final_lammps/all-slots/collection/slot11-reader-pins.json',
        'review/isc27_v4/final_lammps/exclusivity/locked.sh','review/isc27_v4/final_lammps/exclusivity/boundary.yml')]
    if json.loads((HERE/'frozen-scope.json').read_bytes()) != scope():
        raise ValueError('suite applicability differs from its prequalification freeze')
    return dict(rows=scope(),repetitions=5,fail_open='qualification only',q6=False,
                stop=['missing acknowledgement','missing export','closure failure','storage below threshold'],
                files={str(p.relative_to(REPO)):sha(p) for p in local+[HERE/'expected-causes.json',HERE/'frozen-scope.json',HERE/'submitline-pins.json']+pinned})

def verify(path):
    if json.loads(path.read_bytes())!=manifest():raise ValueError('suite freeze mismatch')
