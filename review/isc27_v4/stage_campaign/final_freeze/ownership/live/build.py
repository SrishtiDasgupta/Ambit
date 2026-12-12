"""Build the disposable qualification bundle using the pinned positive control as its base."""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

here = Path(__file__).resolve().parent
freeze = here.parents[1]
repo = freeze.parents[3]
base = json.loads((freeze/'e2e/positive-build.json').read_bytes())
shared = sys.argv[1:] == ['--shared']
assert shared or not sys.argv[1:]
tag = (here/('shared-tag' if shared else 'tag')).read_text().strip()
entry = here/('shared_entry.py' if shared else 'entry.py')
assert re.fullmatch('f23e2e[0-9]+',tag)
out = repo/'temp'/('isc-campaign-shell-'+tag)
out.mkdir(mode=0o700,exist_ok=True)
original = repo/'temp'/('isc-campaign-shell-'+base['tag'])/'controls.pyz'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(original) == base['bundle_sha256']
bundle = out/'controls.pyz'
with zipfile.ZipFile(original) as src, zipfile.ZipFile(bundle,'w') as dst:
    for m in src.infolist():
        dst.writestr(m,entry.read_bytes() if m.filename == 'entry.py' else src.read(m))
    if shared:
        dst.writestr('fixed_guard_control.py', (here/'entry.py').read_bytes())
with zipfile.ZipFile(bundle) as z:
    assert z.testzip() is None
    compile(z.read('entry.py'),'entry.py','exec')
candidate = json.loads((freeze/'deployment/capture.json').read_bytes())
assert candidate['capture_scope']=='observed-uid'
candidate['enrolled_qualification'] = True
(out/'candidate.json').write_text(json.dumps(candidate,sort_keys=True))
print(json.dumps(dict(tag=tag,base_sha256=sha(original),entry_sha256=sha(entry),
    bundle_sha256=sha(bundle),candidate_sha256=sha(out/'candidate.json')),indent=2))
