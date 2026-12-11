"""Screen readable host paths against the operator and historical study sources."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import sys

host = sys.argv[1]
private = Path('/nfshome/ambit-operator-95475e6f')
checkout = Path('/nfshome/ambit-old-trials-20261211/user_srishti-working-checkout')
previous = Path('/nfshome/ambit-account-postarchive-20261211/catalogs')
pins = json.loads((private/'review/isc27_v4/stage_campaign/option_b/qualification/private-hashes.json').read_bytes())
for base in (private/'src/ambit', checkout/'src/ambit', Path('/var/lib/ambit-option-b/references')):
    for path in base.rglob('*'):
        if not path.is_symlink() and path.is_file() and path.suffix in ('.py','.c','.h','.json','.sh'):
            data = path.read_bytes()
            if len(data.strip()) > 100:
                pins.setdefault(str(len(data)), {})[hashlib.sha256(data).hexdigest()] = str(path.relative_to(base))
catalogs = {}
for directory in previous.iterdir():
    closure = json.loads((directory/'closure.json').read_bytes())
    actual = os.getxattr('/cvmfs/'+directory.name,'user.root_hash').decode()
    assert actual == closure['root_hash']
    catalogs[directory.name] = actual
pattern = re.compile(r'/src/ambit/|/ambit_campaign_receipt/|/(?:controls\.pyz|scientific-fixture\.tar\.gz|lammps_task_oracle\.py|isc_(?:scope|campaign)[^/]*\.py|reference\.json|fixture\.json|check_(?:noaa|gr4j)\.py)$')
inventory = Path(host+'.inventory.gz')
result = {'host':host,'scan':json.loads(Path(host+'.errors').read_bytes()),'catalog_roots':catalogs,
          'inventory_sha256':hashlib.sha256(inventory.read_bytes()).hexdigest(),
          'digests':sum(map(len,pins.values())), 'matches':[], 'errors':[]}
with gzip.open(inventory,'rt') as rows, Path(host+'.summary.json').open('w') as stream:
    user=pwd.getpwnam('user_srishti')
    os.initgroups(user.pw_name,user.pw_gid)
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    for line in rows:
        path,_,mode,_,_,_=json.loads(line)
        if not stat.S_ISREG(mode) or path.startswith(('/sys/','/dev/','/proc/')):
            continue
        try:
            current=os.stat(path)
            candidates=pins.get(str(current.st_size),{})
            if not candidates and not pattern.search(path):
                continue
            with open(path,'rb') as f:
                digest=hashlib.sha256(f.read(current.st_size+1)).hexdigest() if candidates else None
            if pattern.search(path) or digest in candidates:
                result['matches'].append([path,candidates.get(digest)])
        except (FileNotFoundError,PermissionError,NotADirectoryError):
            continue
        except OSError as exc:
            result['errors'].append([path,exc.errno])
    json.dump(result,stream,indent=2)
