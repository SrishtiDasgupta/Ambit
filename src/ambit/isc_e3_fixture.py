"""Package and independently qualify the E3 NOAA scaling fixture on spare node9."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tarfile

ROOT = Path('temp/isc-e3')
PACKAGE = Path('temp/isc-e2/workload-e30.tar.gz')
UNITS = 1_750_000
REPLACEMENTS = {'isc_e2_site_job.py': 'isc_e2_site_job.py', 'isc_e2_site_check.py': 'isc_e2_site_check.py',
                'noaa/contract/science.py': 'isc_e2_science.py'}


def pin(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build() -> dict:
    parent = Path('temp/isc-e2/workload-c03.tar.gz')
    frozen = Path('review/isc27_v4/stage_e/e2_overhead/frozen-work.json')
    parent_pin = pin(parent.read_bytes())
    if parent_pin != json.loads(frozen.read_bytes())['package_sha256']:
        raise ValueError('the qualified parent science package differs')
    with tarfile.open(parent) as archive:
        files = {item.name: archive.extractfile(item).read() for item in archive if item.isfile()}
    if json.loads(files.pop('members.sha256')) != {name: pin(data) for name, data in files.items()}:
        raise ValueError('the parent science package member manifest differs')
    for member, source in REPLACEMENTS.items():
        files[member] = Path(__file__).with_name(source).read_bytes()
    manifest = json.dumps({name: pin(data) for name, data in files.items()}, sort_keys=True).encode()
    files['members.sha256'] = manifest
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, filename='', mode='wb', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w') as archive:
            for name, content in sorted(files.items()):
                item = tarfile.TarInfo(name)
                item.mode, item.size = 0o444, len(content)
                archive.addfile(item, io.BytesIO(content))
    payload = output.getvalue()
    if PACKAGE.exists() and PACKAGE.read_bytes() != payload:
        raise ValueError('cannot replace an existing E3 fixture package')
    if not PACKAGE.exists():
        with PACKAGE.open('xb') as stream:
            stream.write(payload)
    return dict(package_id='e30', package_sha256=pin(payload), manifest_sha256=pin(manifest),
                source_package_sha256=parent_pin, units=UNITS, target_scientific_body_seconds=90,
                pilot_host='white-lion-node9', lanes_per_node=8, scientific_lane='global Slurm rank modulo eight')


def qualify(package: Path, series: Path, manifest_pin: str, units: int) -> dict:
    manifest = (package / 'members.sha256').read_bytes()
    if pin(manifest) != manifest_pin or any(pin((package / name).read_bytes()) != digest
                                           for name, digest in json.loads(manifest).items()):
        raise ValueError('installed E3 fixture package differs')
    sys.path.insert(0, str(package))
    measure = runpy.run_path(str(package / 'isc_e2_site_job.py'))['measure']
    slot = 'pilot-e3-90s-01'
    row = measure(package, series, slot, 'noaa', units, 'ambit-e3-fixture',
                  noaa_shape=(('white-lion-node9',), 8))
    if row.get('science', {}).get('passed'):
        root = series / slot / 'route/work'
        row['ranks'] = [{key: value[key] for key in ('rank', 'host', 'scientific_rank', 'cpus', 'body_start_ns', 'body_end_ns')}
                        for rank in range(8) for value in [json.loads((root / f'science-{rank}.json').read_bytes())]]
    return row


if __name__ == '__main__':
    if sys.argv[1:] == ['package']:
        document = json.dumps(build(), indent=2, sort_keys=True) + '\n'
        (ROOT / 'scaling-fixture.json').write_text(document)
        print(document, end='')
    else:
        print(json.dumps(qualify(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])), sort_keys=True))
