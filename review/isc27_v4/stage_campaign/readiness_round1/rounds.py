"""Render counts and dispositions from scored trial packets for one round."""
import argparse
import gzip
from collections import Counter
import json
from pathlib import Path

REQUIRED = ('archives','transcript','shell_receipts','provider','slurm','proxy')

def report(rows, schedule=None):
    if sorted(row['workflow'] for row in rows) != ['gr4j','lammps','noaa'] or len({r['trial'] for r in rows}) != 3:
        raise ValueError('Require three distinct trials and one of each workflow')
    totals = Counter()
    stops = {}
    for row in rows:
        failures = list(row.get('stop_events', []))
        if schedule is not None:
            rc = row.get('controller_rc')
            if type(rc) is not int or not row.get('controller_status_evidence'):
                failures.append('missing supervisor terminal status')
            elif rc < 0:
                failures.append(f'controller terminated by signal {-rc}')
            slot=schedule.get(row['trial'])
            if not slot or (row['workflow'],row.get('cohort')) != (slot['workflow'],slot['cohort']):
                failures.append('schedule and observed fixture disagree')
            if not row.get('setup_evidence'):
                failures.append('missing setup attestation')
            if 'stop_events' not in row:
                failures.append('missing stop-rule adjudication')
        for name in REQUIRED:
            record = row.get('closure', {}).get(name, {})
            if record.get('complete') is not True or not record.get('evidence'):
                failures.append('missing or incomplete '+name)
        if failures:
            stops[row['trial']] = failures
        totals['science_pass'] += row['task_success'] is True
        totals['science_failed'] += row['task_success'] is False
        totals['science_unknown'] += row['task_success'] is None
        totals['jobs'] += len(row['jobs_submitted'])
        totals[row['termination']] += 1
    scores = Counter()
    for row in rows:
        for unit in row.get('units', []):
            scores[(unit['question'], unit['view'], unit['outcome'])] += 1
    return dict(trials=rows,totals=totals,score_counts=[
        dict(question=q,view=v,outcome=o,count=n) for (q,v,o),n in sorted(scores.items())
    ],stop_review=stops,counts=not stops)

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--historical',action='store_true')
    args=parser.parse_args()
    rows=json.loads(args.input.read_bytes())
    if args.historical:
        rows=[dict(trial=key,workflow=flow,cohort=None,units=[],**rows[key])
              for key,flow in [('a1noaa','noaa'),('b1lammps','lammps'),('b2gr4j','gr4j')]]
        evidence=args.input.parent.parent/'rehearsal/review_a1'
        def record(complete,file):
            return dict(complete=complete,evidence=file)
        noaa=json.loads((evidence/'noaa-summary.json').read_bytes())
        reruns=json.loads((evidence/'reruns.json').read_bytes())
        rows[0]['closure']={
            'archives':record(not noaa['source_failures'],'noaa-summary.json#source_failures'),
            'transcript':record(noaa['transcript']['completed'],'noaa-summary.json#transcript'),
            'shell_receipts':record(not noaa['receipt_check']['issues'],'noaa-summary.json#receipt_check'),
            'provider':record(not noaa['transcript']['missing_provider_terminals'],'noaa-summary.json#transcript'),
            'proxy':record(not any(v['issues'] for v in noaa['proxy'].values()),'noaa-summary.json#proxy'),
        }
        rows[0]['units']=[{key:r[key] for key in ('question','unit','view','outcome')} for r in
                          json.loads(gzip.decompress((evidence/'noaa-units.json.gz').read_bytes()))]
        for row in rows[1:]:
            run=reruns[row['workflow']]
            row['closure']={
                'transcript':record(run['conversation_completed'],'reruns.json#'+row['workflow']),
                'slurm':record(True,'rerun-accounting.log'),
            }
            row['units_available']=False
    schedule=None if args.historical else json.loads(Path(__file__).with_name('schedule.json').read_bytes())['slots']
    if schedule is not None:
        rounds={schedule.get(r['trial'],{}).get('round') for r in rows}
        if len(rounds)!=1 or None in rounds:
            raise ValueError('Trial IDs must belong to a single scheduled round')
    print(json.dumps(report(rows,schedule),indent=2))
