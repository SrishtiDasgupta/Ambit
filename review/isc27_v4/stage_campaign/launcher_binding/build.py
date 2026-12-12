import hashlib
import json
from pathlib import Path
import sys
import zipfile

directory = Path(__file__).resolve().parent
repo = next(p for p in directory.parents if (p/'.git').is_dir())
source = repo/'src/ambit/isc_campaign_shell_site.py'
candidate = json.loads((directory.parent/'readiness_round1/capture.json').read_bytes())
enrolled = '--enrolled' in sys.argv[2:]
if enrolled:
    candidate['enrolled_qualification'] = True
candidate.update(capture_scope='observed-uid',operator_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
(directory/'candidate.json').write_text(json.dumps(candidate,indent=2,sort_keys=True)+'\n')
out=repo/'temp'/('isc-campaign-shell-'+sys.argv[1])
out.mkdir(exist_ok=True)
with zipfile.ZipFile(repo/'temp/isc-campaign-shell-f23udpready02/controls.pyz') as original, zipfile.ZipFile(out/'controls.pyz','w',zipfile.ZIP_DEFLATED) as z:
    for name in original.namelist():
        if name=='__main__.py':
            z.write(directory/'control_entry.py',name)
        else:
            if enrolled and name in ('src/ambit/isc_campaign_shell_receipts.py','src/ambit/isc_campaign_call_witness.py','entry.py'):
                continue
            z.writestr(name,original.read(name))
    if enrolled:
        z.write(directory/'enrolled_entry.py','entry.py')
        for leaf in ('isc_campaign_shell_receipts','isc_campaign_call_witness'):
            name = 'src/ambit/'+leaf+'.py'
            z.write(repo/name,name)
