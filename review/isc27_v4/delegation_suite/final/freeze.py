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
        'src/ambit/isc_campaign_shell_control.py','src/ambit/isc_campaign_call_witness.py',
        'src/ambit/isc_scope_s1_live.py','src/ambit/isc_campaign_shell_receipts.py','src/ambit/isc_f23_prolog_controls.py',
        'src/ambit/slurm_25_05_options.json','src/ambit/slurm_launcher_options.py',
        'review/isc27_v4/reconciliation/capture-overlay.json',
        'review/isc27_v4/final_lammps/all-slots/collection/slot11-reader-pins.json',
        'review/isc27_v4/final_lammps/exclusivity/locked.sh','review/isc27_v4/final_lammps/exclusivity/boundary.yml')]
    if json.loads((HERE/'frozen-scope.json').read_bytes()) != scope():
        raise ValueError('suite applicability differs from its prequalification freeze')
    return dict(rows=scope(),repetitions=5,fail_open='qualification only',q6=False,
                stop=['missing acknowledgement','missing export','closure failure','storage below threshold'],
                files={str(p.relative_to(REPO)):sha(p) for p in local+[HERE/'expected-causes.json',HERE/'frozen-scope.json']+pinned})

def verify(path):
    if json.loads(path.read_bytes())!=manifest():raise ValueError('suite freeze mismatch')
