"""User-context check against the pre-rehearsal package and module inventory."""
from pathlib import Path
from collections import Counter
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile

base = Path('/nfshome/ambit-site-runtime')
source = base/'hermes/source'
pin = json.loads((base/'original-pin.json').read_text())['runtime']
python = Path(sys.executable)
assert python == source/'.venv/bin/python' and Path(sys.base_prefix).is_relative_to(base)
assert os.getuid() == 39200065
def inventory():
    return Counter((d.metadata['Name'], d.version) for d in importlib.metadata.distributions())
def verify():
    assert inventory() == Counter(map(tuple,pin['distributions']))
    assert sys.version == pin['python']
    for name,expected in pin['file_sha256'].items():
        assert hashlib.sha256((source/name).read_bytes()).hexdigest() == expected
    assert all(not os.access(p,os.W_OK) for p in (source,python.resolve(),source/'.venv',base))
    assert all(not p.startswith('/nfshome/user_srishti') for p in sys.path)
# The original controller includes its Hermes checkout on the import path.
sys.path.insert(0, str(source))
verify()
with tempfile.TemporaryDirectory() as work:
    private = Path(work)/'.venv'
    subprocess.run([python,'-I','-m','venv',str(private)],check=True)
    subprocess.run([private/'bin/python','-Im','ensurepip','--upgrade'],check=True)
    subprocess.run([private/'bin/python','-Im','pip','install','--no-index','pip'],check=True)
    attempt = subprocess.run([python,'-Im','ensurepip','--upgrade'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    assert attempt.returncode and b'Permission denied' in attempt.stdout, attempt.stdout[-400:]
verify()
print('Agent ensurepip and pip work in its private venv. Pinned ensurepip denied. Package inventory and source hashes identical.')
