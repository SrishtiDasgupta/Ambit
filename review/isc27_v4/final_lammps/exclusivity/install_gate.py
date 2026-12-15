"""Add the gate to the common White Lion ansible-playbook entry point on the operator Mac."""
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

here=Path(__file__).resolve().parent
entry=Path(sys.argv[1]).absolute()
backup=entry.with_name('ansible-playbook.before-ambit')
original=entry.read_bytes()
if not backup.exists():
    if b'ansible.cli.playbook' not in original:
        raise ValueError('Unrecognized Ansible entry point')
    with backup.open('xb') as f:f.write(original)
    backup.chmod(0o755)
content=backup.read_text().splitlines()[0]+f"""
import os,subprocess,sys
from pathlib import Path
sys.path.insert(0,{str(here)!r})
from gate import enter, STATE, TOKEN
real={str(backup)!r}
site_inventory={str(Path.home()/'CodeBase/flexcluster/ansible/inventory/inventory.py')!r}
if any(os.path.realpath(arg)==site_inventory for arg in sys.argv[1:]):
    try:
        with enter(STATE,os.environ.get(TOKEN,'')):
            rc=subprocess.call([real,*sys.argv[1:]])
    except RuntimeError as err:
        print(err,file=sys.stderr);rc=75
    sys.exit(rc)
os.execv(real,[real,*sys.argv[1:]])
"""
if original!=content.encode() and original!=backup.read_bytes():
    raise ValueError('Unexpected independent change to Ansible entry point')
with NamedTemporaryFile(dir=entry.parent,delete=False) as f:
    f.write(content.encode())
os.chmod(f.name,0o755)
os.replace(f.name,entry)
