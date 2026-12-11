"""Replay the immutable smoke in both manifest and normalization paths."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
from src.ambit.isc_campaign_shell_index import read_groups
from src.ambit.isc_campaign_v4_normalize import call_inventory

def replay(root):
    path=root/'shell-receipts.json'
    groups=json.loads(path.read_bytes())
    indexed,issues=read_groups(path)
    name='background-exit'
    stale={**indexed[name],'status':'success'}
    stale.pop('background_exits',None)
    view=call_inventory(root,{'files':{path.name:{}},'calls':{name:stale}},historical=True)[0][name]
    assert indexed[name]['status']==view['status']=='failed'
    assert view['background_exits']=={'proc_97b755e9e054':17}
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),index=indexed[name],normalization=view,issues=issues)

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        with tarfile.open(here.parent/'readiness_round1/isc-campaign-shell-f23udpready02/white-lion-login-evidence.tar.gz') as arc:
            (root/'shell-receipts.json').write_bytes(arc.extractfile('harness/shell-receipts.json').read())
        print(json.dumps(replay(root),indent=2))
