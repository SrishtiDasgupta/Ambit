"""Summarize actual rerun outcomes from operator and harness evidence."""
from pathlib import Path
import json,tarfile
here=Path(__file__).parent
rows={}
for flow in ('lammps','gr4j'):
    p=here/'evidence'/{'lammps':'b1lammps','gr4j':'b2gr4j'}[flow]
    with tarfile.open(p/'white-lion-login-evidence.tar.gz') as t:
        def record(n):return json.load(t.extractfile(n))
        login=record('qualification.json')
        terminal=login['terminal']
        names=t.getnames()
        outcome_path='harness/evidence/journal/hermes-outcome.json'
        outcome=record(outcome_path) if outcome_path in names else {}
        final=outcome.get('final_response')
        workers={}
        for i in range(1,5):
            host='white-lion-node'+str(i)
            worker=json.loads((p/(host+'-qualification.json')).read_bytes())
            workers[host]=dict(flagged=list(worker['flagged']),jobs={k:dict(status=v.get('status'),
                    closure=(v.get('terminal') or {}).get('capture_lifecycle_complete'))
                    for k,v in worker['observed'].items()})
        samples=[json.loads(line) for line in (p/'reserve-watchdog.jsonl').read_text().splitlines()]
        rows[flow]=dict(controller_rc=login.get('controller_rc'),storage_stop=login.get('storage_stop'),
                        measurement_complete=terminal.get('measurement_complete'),stop_reason=terminal.get('stop_reason'),native_login_complete=terminal.get('capture_lifecycle_complete'),login_failures=terminal.get('collector_failures'),
                        model_calls=outcome.get('api_calls'),conversation_completed=outcome.get('completed'),conversation_failed=outcome.get('failed'),
                        final_response=final,workers=workers,watchdog_samples=len(samples),min_free_bytes=min(s['available'] for s in samples if 'available' in s),
                        verdict_files=[n for n in names if n.startswith('harness/project/') and n.endswith(('verdict.json','science.json','result.json'))])
(here/'reruns.json').write_text(json.dumps(rows,sort_keys=True,indent=2)+'\n')
