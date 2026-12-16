"""Build the scripted workload against the qualified Hermes and worker capture."""
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
SUITE = HERE.parent / 'delegation_suite/final'
sys.path.insert(0, str(SUITE))
from prepare import build, qualification_candidate, REPO, save
from qualify_g import verify_freeze
from run_suite import BASE

def prepare(tag, label):
    verify_freeze()
    folder = REPO / 'temp' / ('isc-campaign-shell-' + tag)
    build(folder, BASE, tag, label, 'G', False, Path('/opt/ambit/delegation-suite-final/tools'), Path('/etc/slurm/slurm.conf'))
    archive = folder / 'controls.pyz'
    updated = folder / 'workload.pyz'
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(updated,'x',zipfile.ZIP_DEFLATED) as out:
        for entry in source.infolist():
            if entry.filename == 'fixtures.py':
                out.writestr(entry, "def cases(window,root,calls,config):\n    return [('rq4-submit',str(root/'submit.sh'),{'timeout':900})]\n")
            else:
                out.writestr(entry,source.read(entry))
    updated.replace(archive)
    save(folder/'candidate.json',qualification_candidate(REPO/'src/ambit/isc_campaign_trial_lifecycle.py'))

if __name__ == '__main__':
    prepare(*sys.argv[1:])
