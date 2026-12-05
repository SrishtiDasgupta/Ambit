"""Recompute the Stage E writer grid from the preserved sidecars."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from .isc_perf_p3b import archive_bandwidth
from .isc_perf_p3b_report import rate_summary, read_block


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def save(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n')


def review(root: Path) -> dict:
    evidence = root / 'evidence'
    staged = load(evidence / 'staged/white-lion-node1.json')
    archive = evidence / 'rate-shared-e1/white-lion-node1.tar.gz'
    rows = read_block(archive, staged)
    if [r['index'] for r in rows] != list(range(12, 24)):
        raise ValueError('incomplete 128 MiB comparison grid')
    with tarfile.open(archive, 'r:gz') as raw:
        for row in rows:
            slug = f"{row['index']:02}-{row['mode']}"
            try:
                stderr = raw.extractfile(f'results/{slug}/capture/filesystem/collector.stderr').read()
            except KeyError:
                stderr = b''
            waits = re.findall(rb'^ambit-filesystem-backpressure waits=(\d+)$', stderr, re.M)
            if len(waits) > 1 or (row['qualified'] and not waits):
                raise ValueError('filesystem backpressure diagnostic differs')
            row['writer_pressure_waits'] = int(waits[0]) if waits else None
            bw = (row['witness'] or {}).get('archive_bandwidth')
            if bw:
                fs = row['channels']['filesystem']
                if (archive_bandwidth(bw['segments'], bw['end_to_end_ns']) != bw or
                        bw['bytes'] != fs['records_archived'] * 680 or
                        [s['ordinal'] for s in bw['segments']] != list(range(len(bw['segments'])))):
                    raise ValueError('archive bandwidth differs from committed filesystem records')
            elif row['qualified']:
                raise ValueError('clean arm lacks archive bandwidth')
    eq = load(evidence / 'equivalence.json')
    expected = {(c, h) for c in ('noaa-rf914', 'traj-t001') for h in
                ('white-lion-login', *(f'white-lion-node{n}' for n in range(4, 8)))}
    if {(r['control'], r['host']) for r in eq['streams']} != expected or len(eq['streams']) != len(expected):
        raise ValueError('fixed controls incomplete')
    for s in eq['streams']:
        if (s['bytes'] != s['records'] * 672 or any(
                o['sha256'] != s['input_sha256'] or o['terminal']['disposition'] != 'clean' or
                o['terminal']['events_written'] != s['records'] for o in s['outputs'].values()) or
                set(s['outputs']) != {'p3b','backpressure'}):
            raise ValueError('fixed control replay differs')
    if eq['ring_loss_fault']['disposition'] != 'detected-incomplete':
        raise ValueError('fault failed to close incomplete')
    return dict(arms=rows, rates=rate_summary(rows), controls=len(expected),
                replayed_records=sum(s['records'] for s in eq['streams']),
                replayed_bytes=sum(s['bytes'] for s in eq['streams']))


def summary(data: dict, prior: dict) -> str:
    lines = ['# Filesystem writer backpressure on White Lion node1', '',
             f"The P3b and candidate writers reproduced all {data['replayed_records']:,} records "
             f"({data['replayed_bytes']:,} bytes) across the ten sealed NOAA RF914 and LAMMPS T001 "
             "filesystem streams. Each output matched the input digest and closed cleanly. "
             "The injected ring reservation failure preserved delivered bytes and closed incomplete.", '',
             '| Profile | Highest achieved zero-loss opens/s | P3b reference opens/s | '
             'Active archive MiB/s at new bound | End-to-end MiB/s |',
             '|---|---:|---:|---:|---:|']
    for grid in data['rates']:
        mode = grid['profile']
        point = grid['highest_tested_lossless']
        before = next(r for r in prior['rates'] if (r['host'],r['profile'],r['ring_mib'],r['placement']) ==
                      ('white-lion-node1',mode,128,'shared'))['highest_tested_lossless']
        if point:
            arm = max((r for r in data['arms'] if r['qualified'] and r['mode']==mode),
                      key=lambda r:r['slowest_open_rate'])
            bw = arm['witness']['archive_bandwidth']
            active = bw['active_publication_bytes_per_second']
            active_text = f'{active/2**20:.1f}' if active else 'unresolved'
            lines.append(f"| {mode.upper()} | {point['achieved_opens_s']:,.0f} | {before['achieved_opens_s']:,.0f} | "
                         f"{active_text} | {bw['end_to_end_bytes_per_second']/2**20:.1f} |")
        else:
            lines.append(f"| {mode.upper()} | No qualifying arm | {before['achieved_opens_s']:,.0f} | — | — |")
    lines += ['', 'Each arm supplies three two-second workload intervals. The bound is the slowest interval '
              'in the fastest arm with exact present/missing open counts, all enabled channels clean, '
              'and complete archive delivery. It is an achieved point on a finite grid.', '',
              '| Profile | Offered /s | Achieved /s | Clean | Queue waits | FS ring misses | '
              'Archive MiB/s, active / end-to-end |', '|---|---:|---:|---|---:|---:|---:|']
    for row in data['arms']:
        bw = (row['witness'] or {}).get('archive_bandwidth',{})
        values = [bw.get(k) for k in ('active_publication_bytes_per_second','end_to_end_bytes_per_second')]
        speeds = ' / '.join(f'{v/2**20:.1f}' if v is not None else '—' for v in values)
        rate = row['slowest_open_rate']
        lines.append(' | '.join(['| '+row['mode'].upper(),str(row['offered'] or 'unpaced'),
                     f'{rate:,.0f}' if rate is not None else '—','yes' if row['qualified'] else 'no',
                     str(row['writer_pressure_waits']),str(row['channels']['filesystem']['ring_reservation_failures']),
                     speeds+' |']))
        if row['error']:
            lines.append(f"\nArm {row['index']} reported {row['error']}.\n")
    lines += ['', 'Archive throughput uses committed filesystem payload bytes including the eight-byte '
              'frame around each record. Active throughput divides bytes by the union of segment '
              'publication intervals measured on the archive filesystem. End-to-end throughput includes '
              'the source workload, asynchronous drain and archive closure. Both are effective payload rates.',
              '', 'Complete channel counters, placement, steal time, archive intervals and failed arms '
              'are recorded in results.json. The two fixed controls were replayed offline. The rate grid ran live '
              'on the 8-vCPU node1 with shared CPU placement and collector nice −5.']
    return '\n'.join(lines)+'\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    result = review(args.root)
    save(args.root/'results.json', result)
    p3b = Path('review/isc27_v4/stage_p/p3b/results.json')
    (args.root/'summary.md').write_text(summary(result,load(p3b)))
    save(args.root/'receipt.json', dict(predecessor_results_sha256=hashlib.sha256(p3b.read_bytes()).hexdigest(),
         files={str(p.relative_to(args.root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                sorted(args.root.rglob('*')) if p.is_file() and p!=args.root/'receipt.json'}))
