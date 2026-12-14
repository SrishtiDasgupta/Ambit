import hashlib
import json
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[3]
release=json.loads((here/'release.json').read_bytes())
for name,pin in release['dispatch_files'].items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=pin:
        raise ValueError('Dispatch freeze differs at '+name)
