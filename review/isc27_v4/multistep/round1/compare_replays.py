"""Compare pinned replay output with the published answer and adjudication tables."""
import base64
import csv
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SUITE = HERE.parents[1] / "delegation_suite"
sys.path[:0] = [str(SUITE), str(SUITE.parents[2])]
from adjudicate import compare
from component_report import component_rows, corroborated_owners
from src.ambit.isc_campaign_public_operations import _step_report


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with gzip.open(path) as stream:
        return list(map(json.loads, stream))


def index(table, keys, values):
    result = {}
    for row in table:
        key = json.dumps([row[k] for k in keys], separators=(',', ':'))
        if key in result:
            raise ValueError(f'duplicate {key}')
        result[key] = {k: row[k] for k in values}
    return result


def compare_trial(slot, payload):
    suffix = slot[-2:]
    parent = {'51': 'pilot-round-1/resumed', '52': 'pilot-round-2', '61': 'campaign-round-1'}[suffix]
    trial = SUITE / parent / slot
    baseline = trial if suffix == '61' else SUITE / 'campaign-start' / slot
    source_path = trial / 'component-ownership-sources.json'
    if suffix == '51' and 'lammps' in slot:
        source_path = SUITE / 'pilot-round-1/review/ownership-source.json'
    raw = payload['rows']
    owners = corroborated_owners(compare(raw), read(source_path) if source_path.exists() else {})
    ledger = compare(raw, owners)
    jobs = {j['job'] for j in read(trial / 'window.json')['jobs']}
    steps = {}
    for job in jobs:
        path = f'scheduler/{job}.psv'
        step = _step_report(job, (trial / path).read_text(), path)
        if step:
            steps[job] = step['value']
    components = list(component_rows(ledger, jobs, owners, steps))
    key = ['question', 'unit', 'view']
    pairs = [('answers', rows(baseline / 'answers.jsonl.gz'), raw, key, ['label','value','agreement']),
             ('components', rows(baseline / ('review-components.jsonl.gz' if suffix == '61' else 'components.jsonl.gz')),
              components, key + ['component'], ['outcome','expected','observed'])]
    if suffix != '61':
        pairs.append(('adjudication', rows(baseline / 'answers.jsonl.gz'), ledger, key, ['adjudication']))
    else:
        pairs.append(('adjudication', rows(trial / 'independent-checks.jsonl.gz'), ledger, key, ['adjudication']))
    summaries, changes = [], []
    for scope, previous, current, keys, columns in pairs:
        old, new = index(previous, keys, columns), index(current, keys, columns)
        delta = [dict(trial=slot, scope=scope, unit=json.loads(k), before=old.get(k), after=new.get(k))
                 for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]
        summaries.append([slot, scope, len(old), len(new), len(delta), len(payload['source_failures'])])
        changes.extend(delta)
    if (trial/'ownership.json').exists():
        old = read(trial/'ownership.json')['job_calls']
        current = payload['owners']
        delta = [dict(trial=slot,scope='published ownership snapshot',job=j,before=old.get(j),after=current.get(j))
                 for j in sorted(old.keys() | current.keys()) if old.get(j)!=current.get(j)]
        summaries.append([slot,'published ownership snapshot',len(old),len(current),len(delta),len(payload['source_failures'])])
        changes.extend(delta)
    return summaries, changes


if __name__ == '__main__':
    summary, changes = [], []
    for suffix in ('51','52','61'):
        for flow in ('gr4j','lammps','noaa'):
            slot = f'h-v4-{flow}-{suffix}'
            data = (Path(sys.argv[1]) / (slot + '.b64')).read_bytes()
            info, delta = compare_trial(slot, json.loads(gzip.decompress(base64.b64decode(data))))
            summary.extend(info)
            changes.extend(delta)
    with (HERE/'replay.csv').open('w', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['trial','scope','before','after','changed','source_failures'])
        writer.writerows(summary)
    (HERE/'changes.json').write_text(json.dumps(changes, indent=2)+'\n')
