"""Summarize F2.3 NOAA shutdown evidence and the retained E2b comparison."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import median
import sys

NOW = Path(__file__).resolve().parent / 'noaa_inputs'
PRIOR = Path('review/isc27_v4/stage_g/e2b/runs')


def measure(paths):
    rows = []
    for path in paths:
        raw = path.read_bytes()
        record = json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)
        if record['mode'] != 'default':
            continue
        login = record['hosts']['white-lion-login']
        policy = login['release']['capture_profile']['storage']
        terminal = login['terminal']
        storage = terminal['storage']
        success = storage['streams'].get('success', {})
        if not success:
            continue
        rows.append(dict(job=record['ordinary']['job'], arm=record['slot'], input_sha256=sha256(raw).hexdigest(),
                         input=path.relative_to(Path.cwd()).as_posix() if path.is_absolute() else str(path), source=success['source_context'], success_bytes=success['bytes_read'],
                         success_segments=success['storage_pressure']['seal_count'],
                         success_seconds=policy.get('success_segment_seconds', policy['segment_seconds']),
                         shutdown_seconds=policy['worker_stop_seconds'], source_exit=terminal['collector_exit_codes'],
                         published_terminals=sorted(storage['archive_terminal_receipts']),
                         delivery=storage['delivery_workers'], errors=storage['errors'], backlog=storage['backlog']))
    return sorted(rows, key=lambda row: int(row['job']))


def summarize(rows):
    segments = [row['success_segments'] for row in rows]
    return dict(observed_arms=len(rows), median_success_segments=median(segments),
                range_success_segments=[min(segments), max(segments)],
                shutdown_failures=sum(any(err.get('error_type') == 'DeliveryWorkerExit' for err in row['errors']) for row in rows))


def main():
    old = measure(PRIOR.glob('*noaa-cmp*'))
    current = measure(NOW.glob('arm-*.json.gz'))
    out = dict(e2b=summarize(old), f23=summarize(current), e2b_arms=old, f23_arms=current)
    Path(sys.argv[1]).write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
