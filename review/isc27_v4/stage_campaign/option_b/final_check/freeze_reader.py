"""Fingerprint the candidate and the reviewed release from which it was built."""
import hashlib
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
tree=Path(sys.argv[1])
digest=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
prior=json.loads((here.parents[1]/'scorer_v4/freeze.json').read_bytes())
files={name:digest(tree/name) for name in prior['sources'] if name.startswith('src/ambit/') and (tree/name).is_file()}
for name in ['src/ambit/isc_campaign_public_inputs.py', *[str(p.relative_to(tree)) for p in
             (tree/'review/isc27_v4/stage_campaign/option_b/projects').glob('*/README.md')]]:
    files[name]=digest(tree/name)
assert json.loads((here/'natural.json').read_bytes())['adapter_match']
result=json.loads((here/'regression.json').read_bytes())
assert result['main']['AMBIT']=={'correct':135,'wrong':0,'unknown':25}
assert not result['main']['differences'] and len(result['s3c'])==10 and all(r['identical'] for r in result['s3c'])
identity=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()
(here/'reader-freeze.json').write_text(json.dumps(dict(base='95475e6f',sources=files,sha256=identity,
     checks={p:digest(here/p) for p in ['regression.json','natural.json']}),indent=2,sort_keys=True)+'\n')
print(identity)
