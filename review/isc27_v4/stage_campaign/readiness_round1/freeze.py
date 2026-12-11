"""Seal the capture inputs only after verifying the two live capture sessions."""
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parent
repo=root.parents[3]
sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
control=json.loads((root/'control-final.json').read_bytes())
candidate=json.loads((root/'capture.json').read_bytes())
native={}
for host,pins in candidate['native_artifacts_by_host'].items():
    native[host]={**pins,'runtime.pyz':candidate['runtime_sha256']}
    assert native[host]['network_connect_shutdown_collector']==control['active_collector_sha256']
jobs=[j for h in control['hosts'].values() for j in h['captured'].values()]
assert len(jobs)==2
for job in jobs:
    assert job['closed'] and job['capture_complete'] and job['unacknowledged_bytes']==0
    assert not job['storage_errors'] and set(job['collector_exits'].values())=={0}
    assert job['network_terminal']['disposition']=='clean'
    assert [r['port'] for r in job['matching_frames']]==[0,53535,53]
paths=set(candidate['source_sha256'])|{
    'src/ambit/sensors/network/network_socket_shutdown_collector_v03.c',
    'src/ambit/sensors/network/network_connect_qualification_collector_v01.c',
    'src/ambit/isc_campaign_shell_receipts.py','src/ambit/isc_campaign_shell_agent.py',
    'src/ambit/isc_campaign_proxy_evidence.py',
    'review/isc27_v4/stage_f24/release_bundle/runtime.pyz'}
runtime=repo/'review/isc27_v4/stage_f24/release_bundle/runtime.pyz'
assert sha(runtime)==candidate['runtime_sha256']
release=dict(effective_native_pins=native,sources={name:sha(repo/name) for name in sorted(paths)},
             control_sha256=sha(root/'control-final.json'),candidate_sha256=sha(root/'capture.json'),
             predecessor_candidate_sha256=candidate['collector_update']['predecessor_candidate_sha256'],
             reader_sha256=json.loads((root.parent/'strict_admission/reader-freeze.json').read_bytes())['sha256'])
(root/'capture-freeze.json').write_text(json.dumps(release,indent=2,sort_keys=True)+'\n')
print(sha(root/'capture-freeze.json'))
