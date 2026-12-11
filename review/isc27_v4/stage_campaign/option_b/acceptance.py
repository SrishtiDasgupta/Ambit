"""Summarize three operator-adjudicated trial packets without replacing missing units."""
import argparse
import json
from pathlib import Path


def assess(packets: list[dict]) -> dict:
    workflows = [p['workflow'] for p in packets]
    if sorted(workflows) != ['gr4j','lammps','noaa'] or len({p['trial'] for p in packets}) != 3:
        raise ValueError('Require exactly one unique trial for each workflow')
    checks = ('archives','transcript','shell_receipts','provider','slurm','proxy')
    incomplete = {}
    submitters = []
    scored = set()
    for trial in packets:
        bad = []
        for source in checks:
            receipt = trial['closure'].get(source,{})
            if receipt.get('complete') is not True or not receipt.get('evidence'):
                bad.append(source)
        if bad:
            incomplete[trial['trial']] = bad
        jobs = {str(r['job_id']) for r in trial['allocations'] if r.get('sacct_evidence') and
                str(r['job_id']).isdecimal() and r.get('partition') == 'ambit'}
        if jobs:
            submitters.append(trial['trial'])
        for unit in trial['units']:
            if unit.get('question') not in ('Q1','Q3') or str(unit.get('job')) not in jobs:
                continue
            rows = unit['views']
            if (unit.get('independent_witness') and set(rows) == {'V1','V2','V3','V4','AMBIT'} and
                    all(label in ('correct','wrong','unknown') for label in rows.values()) and
                    any(label in ('correct','wrong') for label in rows.values())):
                scored.add(unit['question'])
    return dict(passed=not incomplete and len(submitters)>=2 and scored=={'Q1','Q3'},
                incomplete=incomplete,trials_with_jobs=submitters,scored_questions=sorted(scored))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packets',type=Path)
    result = assess(json.loads(parser.parse_args().packets.read_bytes()))
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
