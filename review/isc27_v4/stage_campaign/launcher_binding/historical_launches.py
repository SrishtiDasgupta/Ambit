"""Enumerate site launcher executions from the nine sealed login streams."""
import hashlib
import json
from pathlib import Path
import tarfile
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

here = Path(__file__).resolve().parent
repo = next(path for path in here.parents if (path/'.git').exists())
rows = []
for number in range(1, 4):
    for packet in sorted((here.parent/f'round{number}').rglob('packet.json')):
        meta = json.loads(packet.read_bytes())
        name = 'white-lion-login-evidence.tar.gz'
        archive = repo/'temp'/('isc-campaign-shell-' + meta['capture_tag'])/name
        expected = meta['archive_sha256'][name]
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == expected
        with tarfile.open(archive) as source:
            success = decode_successful_exec_with_stdout(source.extractfile('replay/success/events.jsonl').read())
            terminal = json.load(source.extractfile('replay/capture-terminal.json'))
        images = [r for r in success if hasattr(r, 'filename')]
        launchers = [dict(pid=r.tgid, seq=r.sequence, file=r.filename.decode(errors='replace'))
                     for r in images if r.filename.split(b'/')[-1] in (b'srun', b'salloc')]
        rows.append(dict(trial=packet.parent.name, archive_sha256=expected, images=len(images),
                         launchers=launchers, truncated=sum(r.filename_truncated for r in images),
                         lifecycle_complete=terminal['capture_lifecycle_complete'],
                         collector_exit=terminal['collector_exit_codes']['success']))
assert len(rows) == 9
print(json.dumps(rows, indent=2))
