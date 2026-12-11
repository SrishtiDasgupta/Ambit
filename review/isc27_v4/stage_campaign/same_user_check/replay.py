"""Reproduce the two production-reader boundary fields with just the archived receipt."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
from src.ambit.isc_campaign_shell_index import read_groups
from src.ambit.isc_campaign_v4_normalize import call_inventory

here = Path(__file__).resolve().parent
archive = here.parent/'readiness_round1/isc-campaign-shell-f23udpready02/white-lion-login-evidence.tar.gz'
with tarfile.open(archive) as stream:
    member = stream.getmember('harness/shell-receipts.json')
    receipt = stream.extractfile(member).read()
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    path = root/'shell-receipts.json'
    path.write_bytes(receipt)
    calls, _ = read_groups(path)
    views, _, _ = call_inventory(root, {'files':{path.name:{}},'calls':calls},historical=True)
    print(json.dumps(dict(archive=archive.name,member=member.name,sha256=hashlib.sha256(receipt).hexdigest(),
                          calls={k:{field:v[field] for field in ('dispatch_ns','returned_ns')}
                                 for k,v in views.items()}), indent=2))
    assert views and all(type(v[k]) is int for v in views.values() for k in ('dispatch_ns','returned_ns'))
