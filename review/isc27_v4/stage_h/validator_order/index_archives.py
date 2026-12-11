"""Index sealed success-stream receipts in the retained run records."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOTS = ('review/isc27_v4/stage_g/e2b/runs', 'review/isc27_v4/stage_h/t6',
         'review/isc27_v4/stage_h/e3', 'temp/isc-scope/contain',
         'temp/isc-f23-qual/noaa/q02/arms', 'temp/isc-f23-qual/noaa/q03/arms')


def receipts(value):
    if isinstance(value, dict):
        ends = value.get('archive_terminal_receipts')
        if isinstance(ends, dict) and isinstance(ends.get('success'), dict):
            yield ends['success']
        for item in value.values():
            yield from receipts(item)
    elif isinstance(value, list):
        for item in value:
            yield from receipts(item)


def inventory():
    sources = defaultdict(list)
    pins = {}
    for leaf in ROOTS:
        root = Path(leaf)
        candidates = sorted(root.rglob('*.json.gz')) if 'review/' in leaf else (
            sorted(root.glob('*-result-*.json')) if 'contain' in leaf else sorted(root.glob('*/record.json')))
        for path in candidates:
            load = gzip.open if path.suffix == '.gz' else open
            with load(path, 'rt') as stream:
                value = json.load(stream)
                if 'contain' in leaf and isinstance(value.get('stdout'), str):
                    try:
                        value = json.loads(value['stdout'])
                    except json.JSONDecodeError:
                        continue
                for receipt in receipts(value):
                    identity = (receipt['archive_root'], receipt['stream_id'])
                    if identity in pins and pins[identity] != receipt['terminal_sha256']:
                        raise ValueError(f'conflicting terminal digests for {identity}')
                    pins[identity] = receipt['terminal_sha256']
                    if str(path) not in sources[identity]:
                        sources[identity].append(str(path))
    return [dict(archive=key[0], stream=key[1], terminal_sha256=pins[key], records=sources[key])
            for key in sorted(pins)]


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(json.dumps(inventory(), indent=2, sort_keys=True) + '\n')
