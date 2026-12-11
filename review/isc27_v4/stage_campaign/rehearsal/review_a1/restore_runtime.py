"""Reversibly withdraw only the known rehearsal-created pip installation."""
from collections import Counter
import base64
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import sys
import tempfile

root, hermes = map(Path, sys.argv[1:])
sys.path[:0] = [str(hermes), str(root/"controls.pyz")]
from src.ambit.hermes_science_trial import _runtime_provenance

pin = json.loads((root/"hermes-pin.json").read_bytes())["runtime"]
actual = _runtime_provenance()
if actual == pin:
    print("Pinned runtime already matches")
    sys.exit(0)
old, new = (Counter(map(tuple, r["distributions"])) for r in (pin,actual))
if (set(k for k in pin if actual[k]!=pin[k]) != {"distributions"} or old-new or
        new-old != {("pip","25.3"):1}):
    raise ValueError("Unexpected drift; preserving installed runtime")
dist = md.distribution("pip")
site = Path(dist.locate_file("")).resolve()
venv = Path(sys.prefix).resolve()
if not site.is_relative_to(venv) or venv != (hermes/".venv").resolve():
    raise ValueError("Unexpected package location")
owned = set()
scripts = set()
for item in dist.files:
    path = Path(dist.locate_file(item)).resolve()
    if not path.exists() and path.suffix==".pyc":
        continue
    if path.parent==venv/"bin" and path.name in ("pip","pip3","pip3.14"):
        scripts.add(path)
    elif not any(path.is_relative_to(site/name) for name in ("pip","pip-25.3.dist-info")):
        raise ValueError("Unexpected path in pip RECORD")
    if item.hash:
        content = hashlib.new(item.hash.mode,path.read_bytes()).digest()
        if base64.urlsafe_b64encode(content).decode().rstrip("=")!=item.hash.value:
            raise ValueError("Installed file differs from pip RECORD")
    owned.add(path)
dirs=[site/"pip",site/"pip-25.3.dist-info"]
if any(p.is_symlink() or not p.is_dir() for p in dirs):
    raise ValueError("Unexpected pip package directory")
if any(p.resolve() not in owned and p.suffix!='.pyc' for d in dirs for p in d.rglob('*') if p.is_file()):
    raise ValueError("Unrecorded package file")
backup=Path(tempfile.mkdtemp(prefix='.ambit-rehearsal-pip-backup-',dir=venv))
moved=[]
try:
    for source in [*dirs,*sorted(scripts)]:
        target=backup/source.relative_to(venv)
        target.parent.mkdir(parents=True,exist_ok=True)
        source.rename(target)
        moved.append((source,target))
    if _runtime_provenance()!=pin:
        raise ValueError("Restored inventory does not match the frozen runtime")
except BaseException:
    for source,target in reversed(moved):
        target.rename(source)
    raise
print(json.dumps(dict(verified=True,backup=str(backup),withdrawn=[str(p.relative_to(venv)) for p,_ in moved])))
