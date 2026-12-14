"""Audit closed sources and extract the original open ordinal from each sealed replay."""
import json
from pathlib import Path
import sys
from job import sha
from src.ambit.observer_reconstructed_audit import audit_reconstructed_capture
from src.ambit.nfs_open_identity import open_identities
from src.ambit.isc_scope_replay_source import ScopedReplay
from src.ambit.study_history_noaa import file_records
from src.ambit.isc_campaign_file_lineage import open_access
root=Path(sys.argv[1])
case=root.name
state=json.loads((root/'result.json').read_bytes())
folder=root/'replay'
dest=Path(sys.argv[2])
health=audit_reconstructed_capture(folder,dest,replay_manifest_sha256=state['replay_sha256'],
                                   capture_manifest_sha256=state['capture_sha256'])
assert health['all_sources_clean']
pins={name:digest for digest,name in (r.split('  ',1) for r in (folder/'SHA256SUMS').read_text().splitlines())}
members={k:(folder/k).read_bytes() for k in pins}
replay=ScopedReplay(folder,state['job'],state['host'],members,pins,health['sources'])
rows=file_records(members)
number=state['ordinal']
opened=dict(rows)[number]
key,refs=open_identities(replay,rows)[number]
assert list(key)==state['identity'] and opened.result>=0
read,write,created,mutation=open_access(opened.flags)
if case == 'writer':
    assert write and mutation
    if state.get('workflow') != 'lammps':
        assert created
else:
    assert read
print(json.dumps(dict(job=state['job'],case=case,read=read,write=write,mutation=mutation,
                      clean=True,ordinal=number,flags=opened.flags,handle=key)))
