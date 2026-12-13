import json
from pathlib import Path
import re
import sys
import zipfile

here = Path(__file__).resolve().parent
repo = here.parents[3]
tag = sys.argv[1]
if not re.fullmatch("f23e2e[0-9]+", tag):
    raise ValueError(tag)
out = repo / "temp" / ("isc-campaign-shell-" + tag)
out.mkdir(mode=0o700)
base = here.parent / "final_freeze"
source = json.loads((base/"e2e/positive-build.json").read_bytes())
original = repo/"temp"/("isc-campaign-shell-"+source["tag"])/"controls.pyz"
import hashlib
assert hashlib.sha256(original.read_bytes()).hexdigest() == source["bundle_sha256"]
with zipfile.ZipFile(original) as src, zipfile.ZipFile(out/"controls.pyz","x") as dst:
    for m in src.infolist():
        dst.writestr(m, (here/"entry.py").read_bytes() if m.filename=="entry.py" else src.read(m))
    dst.writestr("fixed_guard_control.py", (base/"ownership/live/entry.py").read_bytes())
candidate = json.loads((base/"deployment/capture.json").read_bytes())
candidate["enrolled_qualification"] = True
(out/"candidate.json").write_text(json.dumps(candidate,sort_keys=True))
