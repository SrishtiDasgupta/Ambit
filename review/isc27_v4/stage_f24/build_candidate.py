"""Pin the F2.4 userspace changes over the qualified F2.3 native bundle."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

STAGE = Path(__file__).resolve().parent
REPO = STAGE.parents[2]
F23 = STAGE.parent / 'stage_f23'
OVERLAYS = ('observer_delivery_worker.py', 'observer_segment_storage.py', 'storage/json_trusted_successful_exec.py')


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def build() -> None:
    predecessor = F23 / 'candidate.json'
    previous = json.loads(predecessor.read_bytes())
    runtime = F23 / 'release_bundle/runtime.pyz'
    if digest(runtime.read_bytes()) != previous['runtime_sha256']:
        raise ValueError('F2.3 runtime pin differs')
    overlays = {f'src/ambit/{leaf}': (REPO / 'src/ambit' / leaf).read_bytes() for leaf in OVERLAYS}
    target = STAGE / 'release_bundle/runtime.pyz'
    target.parent.mkdir(exist_ok=True)
    with ZipFile(runtime) as base, ZipFile(target, 'w') as new:
        if set(overlays) - set(base.namelist()):
            raise ValueError('F2.3 runtime lacks an overlay member')
        for entry in base.infolist():
            name = entry.filename
            new.writestr(entry, overlays[name] if name in overlays else base.read(entry))
    sources = ('src/ambit/isc_f23_prolog.py', 'src/ambit/isc_campaign_shell_site.py',
               'deploy/ansible/isc_f23_prolog_config.yml')
    candidate = dict(previous, version='F2.4', status='qualification-candidate',
        predecessor_sha256=digest(predecessor.read_bytes()), runtime_sha256=digest(target.read_bytes()),
        changed_runtime_members={name: digest(raw) for name, raw in sorted(overlays.items())},
        source_sha256={name: digest((REPO/name).read_bytes()) for name in sources},
        gate_watchdog_seconds=120, delivery_worker_stop_seconds=15)
    (STAGE / 'candidate.json').write_text(json.dumps(candidate, sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    build()
