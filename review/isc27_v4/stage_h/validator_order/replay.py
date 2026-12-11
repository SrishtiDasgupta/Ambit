"""Compare only the native successful-exec timestamp-order acceptance rule."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tarfile

from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from src.ambit.storage import json_trusted_successful_exec as current

LEGACY = 'd070e990:src/ambit/storage/json_trusted_successful_exec.py'


def compare(payload: bytes, old) -> dict:
    def decode(module):
        try:
            return module.decode_successful_exec_with_stdout(payload), None
        except (ValueError, KeyError) as error:
            return None, str(error)

    previous, first = decode(old)
    revised, second = decode(current)
    observations = [row for row in revised or () if isinstance(row, TrustedSuccessfulExecObservation)]
    inversions = [{"previous_sequence": left.sequence, "sequence": right.sequence,
                   "previous_boottime_ns": left.boot_ns, "boottime_ns": right.boot_ns}
                  for left, right in zip(observations, observations[1:]) if left.boot_ns > right.boot_ns]
    if revised is not None and previous is not None and revised != previous:
        raise ValueError('decoded records changed for a previously accepted stream')
    if first and not second and not inversions:
        raise ValueError('acceptance changed without a timestamp inversion')
    return dict(before='accepted' if first is None else 'rejected', after='accepted' if second is None else 'rejected',
                before_error=first, after_error=second, inversions=inversions,
                payload_sha256=sha256(payload).hexdigest(), observations=len(observations))


def main():
    import types
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    legacy = subprocess.check_output(['git', 'show', LEGACY])
    old = types.ModuleType('legacy_success_reader')
    old.__package__ = current.__package__
    exec(compile(legacy, LEGACY, 'exec'), old.__dict__)
    rows = []
    archives = []
    for path in sorted(args.root.rglob('*.tar.gz')):
        captured = 0
        failure = None
        try:
            with tarfile.open(path, 'r|gz') as archive:
                for member in archive:
                    if member.isfile() and member.name.rstrip('/').endswith('success/events.jsonl'):
                        raw = archive.extractfile(member).read()
                        captured += 1
                        verdict = compare(raw, old)
                        rows.append(dict(archive=str(path), member=member.name, **verdict))
        except (OSError, EOFError, tarfile.TarError) as error:
            failure = str(error)
        archives.append(dict(path=str(path), success_streams=captured, read_error=failure))
    stats = Counter(f"{row['before']} → {row['after']}" for row in rows)
    args.output.write_text(json.dumps(dict(old_sha256=sha256(legacy).hexdigest(), counts=dict(stats),
        archives=archives, streams=rows), sort_keys=True, indent=2) + '\n')


if __name__ == '__main__':
    main()
