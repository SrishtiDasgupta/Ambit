"""Measure the fixed same-host concurrency waves from independent witnesses."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median, quantiles

from src.ambit.isc_campaign_shell_review import native
from src.ambit.isc_f23_prolog_review import analyze


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tag')
    p.add_argument('output', type=Path)
    args = p.parse_args()
    root = Path('temp') / ('isc-campaign-shell-' + args.tag)
    gates = Path('temp/isc-f23-prolog')
    result = analyze(native(root), root, gates, args.tag)
    events = defaultdict(list)
    for path in sorted(gates.glob(f'{args.tag}-gates-white-lion-node*.json')):
        raw = json.loads(path.read_bytes())
        requests = {row['job']: row for row in raw['requests']}
        for row in raw['receipts']:
            request = requests[row['job']]
            wave = int(re.search(r'-wave([123])-node[1-4]-[123]$', request['name'])[1])
            key = row['host'], row['boot'], wave
            events[key].extend(((row['started_ns'], 1), (row['finished_ns'], -1)))
    peaks = {}
    for key, moments in events.items():
        current = peak = 0
        for _, change in sorted(moments):
            current += change
            peak = max(peak, current)
        peaks[key] = peak
    summaries = []
    for wave in (1, 2, 3):
        rows = [row for row in result['rows'] if f'-wave{wave}-' in row.get('name', '')]
        ready = sorted(row['prolog_ms']/1000 for row in rows if row['status'] == 'ready')
        delays = sorted(row['prolog_ms']/1000 for row in rows)
        peaks_by_host = {host: peak for (host, boot, level), peak in peaks.items() if level == wave}
        summaries.append(dict(wave=wave, jobs=len(rows), peak_overlapping_prologs=peaks_by_host,
            ready=len(ready), timeouts=sum(row['status']=='timeout' for row in rows),
            bodies_witnessed=sum(row['body_witnessed'] for row in rows),
            first_operations_captured=sum(row['first_operation_captured'] for row in rows),
            worker_archives_closed=sum(row['worker_archive_closed'] for row in rows),
            ready_median_s=median(ready) if ready else None,
            ready_p95_s=quantiles(ready, n=20, method='inclusive')[18] if len(ready)>1 else None,
            ready_max_s=max(ready, default=None), gate_median_s=median(delays) if delays else None,
            gate_max_s=max(delays, default=None)))
    def pins(glob):
        return {row['host']: row['sha256'] for file in gates.glob(glob) if (row := json.loads(file.read_bytes()))}
    before, after = pins(f'{args.tag}-enable-*.json'), pins(f'{args.tag}restored-inspect-*.json')
    if len(before) != 19 or before != after:
        raise ValueError('Slurm rollback does not match the pre-test configuration')
    pins_archive = {path.name: sha256(path.read_bytes()).hexdigest() for path in root.glob('*-evidence.tar.gz')}
    result.update(tag=args.tag, concurrency=summaries, rollback=after, evidence_sha256=pins_archive)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
