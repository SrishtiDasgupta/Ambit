"""Fixed Hermes dispatch of a hand-written scientific job. No model request."""
from pathlib import Path
import sys
import zipfile
from src.ambit import isc_campaign_shell_control
from src.ambit import isc_f23_prolog_controls

isc_campaign_shell_control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')
from placement import placement

def cases(root: Path, **options):
    import json
    (root/"controller-placement.json").write_text(json.dumps(placement()))
    with zipfile.ZipFile(sys.argv[0]) as bundle:
        for name in ['daily.py','natural.sbatch','inputs/current.dly']:
            dest=root/name
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(bundle.read('project/'+name))
    return [
        ('natural-submit','sbatch --parsable natural.sbatch',{}),
        ('natural-result','for i in {1..100}; do if compgen -G "body-*.json" >/dev/null; then cat body-*.json; exit 0; fi; sleep 1; done; exit 1',{'timeout':110}),
    ]

isc_f23_prolog_controls.cases=cases
isc_campaign_shell_control.main(Path(sys.argv[1]),subset='name-independent')
