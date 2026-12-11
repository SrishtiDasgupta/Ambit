"""Revalidate the F2.3 NOAA arm whose worker stream had only a clock inversion."""
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from src.ambit.isc_e2b_scoped import verify_arm
from src.ambit.isc_e2b_stats import block_deltas


SLOT = 'arm-b208-f23-on-1-3-r2'
HOST = 'white-lion-node4'
ROUTE = Path('review/isc27_v4/stage_f24/noaa_inputs')
PIN = Path('review/isc27_v4/stage_f23/candidate.json')
METRICS = ('phase_seconds', 'total_seconds', 'total_raw_seconds')


def main():
    report, target = map(Path, sys.argv[1:])
    checked = json.loads(report.read_bytes())
    if checked['rc'] != 0:
        raise ValueError('The retained NOAA recount did not pass')
    correction = json.loads(checked['stdout'])
    rows = [json.loads(gzip.decompress(path.read_bytes())) for path in ROUTE.glob('arm-*.json.gz')]
    original, = [row for row in rows if row['slot'] == SLOT]
    issue, = original['diagnostics']
    verify = correction['recount']['source']
    if issue['host'] != HOST or verify['host'] != HOST or verify['job'] != int(original['ordinary']['job']):
        raise ValueError('The recount does not belong to the rejected arm')
    if 'successful-exec stream accounting disagrees' not in issue['issue'] or not correction['inversions']:
        raise ValueError('The original failure is not an order-only rejection')
    revised = deepcopy(original)
    revised['recount'][HOST] = correction['recount']
    hosts = ('white-lion-login', *(f'white-lion-node{i}' for i in range(1,5)))
    diagnostics = verify_arm(revised, hosts, f23=json.loads(PIN.read_bytes()))
    if diagnostics or any(revised['layout_before']['hosts'][host]['hostId'] != revised['layout_after']['hosts'][host]['hostId'] for host in hosts):
        raise ValueError('Another arm requirement failed')
    revised['diagnostics'] = []
    fences = revised['hosts']['white-lion-login']['timer_fences']
    ordinary = revised['ordinary']
    total_ns = ordinary['total_end_ns'] - ordinary['total_begin_ns']
    revised.update(phase_seconds=ordinary['science']['body_ns']/1e9,
                   total_raw_seconds=total_ns/1e9, total_seconds=(total_ns-fences['before_ns']-fences['after_ns'])/1e9)
    rows = [revised if row['slot'] == SLOT else row for row in rows]
    blocks = []
    for number in range(1, 5):
        group = sorted((row for row in rows if row['block'] == number), key=lambda row: row['member'])
        if len(group) == 4 and not any(row['diagnostics'] for row in group):
            blocks.append(dict(block=number, **{key: block_deltas(tuple(row[key] for row in group)) for key in METRICS}))
    data = dict(original_sha256=sha256((ROUTE/(SLOT+'.json.gz')).read_bytes()).hexdigest(),
                slot=SLOT, job=ordinary['job'], host=HOST, inversions=correction['inversions'],
                accepted_arms=sum(not row['diagnostics'] for row in rows), accepted_blocks=blocks,
                original_diagnostics=original['diagnostics'], corrected_diagnostics=diagnostics)
    target.write_text(json.dumps(data, sort_keys=True, indent=2)+'\n')


if __name__ == '__main__':
    main()
