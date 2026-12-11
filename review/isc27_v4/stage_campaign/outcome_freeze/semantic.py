"""Audit the sealed readiness transports with the independent native-source verifier."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time


here = Path(__file__).resolve().parent
ready = here.parent/'readiness_round1'
runtime = here.parents[1]/'stage_f24/release_bundle/runtime.pyz'
freeze = json.loads((ready/'capture-freeze.json').read_bytes())
runtime_sha256 = hashlib.sha256(runtime.read_bytes()).hexdigest()
assert all(pins['runtime.pyz']==runtime_sha256 for pins in freeze['effective_native_pins'].values())
assert hashlib.sha256((ready/'control-final.json').read_bytes()).hexdigest()==freeze['control_sha256']
sys.path.insert(0,str(runtime))
from src.ambit import observer_reconstructed_audit as verifier
assert verifier.__file__.startswith(str(runtime)+'/')
control = json.loads((ready/'control-final.json').read_bytes())
results = {}
for host, info in control['hosts'].items():
    archive = ready/control['source']/info['archive']
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == info['sha256']
    for job in info['captured']:
        prefix = 'replay/' if job == 'login' else f'job-{job}/replay/'
        with tempfile.TemporaryDirectory() as tmp, tarfile.open(archive) as tape:
            root = Path(tmp).resolve()
            replay = root/'inputs'
            replay.mkdir(mode=0o700)
            for m in tape:
                if m.isfile() and m.name.startswith(prefix):
                    path = replay/m.name[len(prefix):]
                    assert path.is_relative_to(replay) and '..' not in path.parts
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as out:
                        out.write(tape.extractfile(m).read())
                    assert m.mode & 0o777 == 0o400
                    path.chmod(0o400)
            started=time.monotonic()
            row=verifier.audit_reconstructed_capture(replay,root/'audit.json',trusted_uid=os.geteuid(),
                replay_manifest_sha256=hashlib.sha256((replay/'SHA256SUMS').read_bytes()).hexdigest(),
                capture_manifest_sha256=json.loads((replay/'replay.json').read_bytes())['source_capture_manifest_sha256'])
            assert row['all_sources_replayed'] and row['all_sources_clean']
            assert all(x['status']=='clean' for x in row['sources'].values())
            results[host]=dict(job=job,runtime_sha256=runtime_sha256,seconds=time.monotonic()-started,archive_sha256=info['sha256'],audit=row)
print(json.dumps(results,indent=2))
