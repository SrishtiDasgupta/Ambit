"""Stop gates shared by qualification and measured repetitions."""
import hashlib
import json
from pathlib import Path
import tarfile
from source_index import collect

def verify(raw, planned_calls, archive_digests, storage_samples):
    if not storage_samples or any(not s.get('pass') or s['free_bytes']<s['threshold_bytes'] for s in storage_samples):
        raise ValueError('storage below threshold or unchecked')
    idx=collect(raw,archive_digests)
    journal=[json.loads(line) for line in (raw/'operator-events.jsonl').read_bytes().splitlines()]
    if journal[-1].get('controller_rc')!=0:raise ValueError('controller closure failed')
    for kind in ('dispatch','hermes-return'):
        received=[r['event']['call'] for r in journal if r.get('event',{}).get('kind')==kind]
        if sorted(received)!=sorted(planned_calls):
            raise ValueError('missing or duplicate '+kind)
    for name in archive_digests:
        with tarfile.open(raw/name) as archive:
            q=json.load(archive.extractfile('qualification.json'))
            if name.startswith('white-lion-login-'):
                if q.get('controller_rc')!=0 or q.get('storage_stop'):raise ValueError('login terminal failed')
                targets=[q['terminal']]
            else:
                targets=[r['terminal'] for r in q['observed'].values()]
            for target in targets:
                st=target['storage']
                receipts=st.get('archive_terminal_receipts',{})
                if not receipts or not st.get('archive_publication_complete_for_closed_streams') or set(receipts)!=set(st['streams']):
                    raise ValueError('archive closure failed: '+name)
                for k,stream in st['streams'].items():
                    if stream['status']!='eof' or stream['storage_terminal_sha256']!=receipts[k]['terminal_sha256']:
                        raise ValueError('unsealed archive stream')
    return idx

def fail_open_control(receipts, ready, job):
    rows=[r for r in receipts if str(r['job'])==str(job)]
    if not rows or any(str(r['job'])==str(job) for r in ready):
        raise ValueError('fail-open fixture was not exercised')
    if not all(r['status']=='timeout' and r['gap'] is True and
               118<=(r['finished_ns']-r['started_ns'])/1e9<=125 for r in rows):
        raise ValueError('timeout did not release and mark capture gap')
    return rows

def parity(control, tagged):
    from qualification import compare_pairs
    from suite import scope, PREDICTORS
    keys=('scheduling','exit_states','output_digests','user_comments','science')
    errors=[]
    for key in keys:
        if key not in control or key not in tagged or control[key]!=tagged[key]:
            errors.append(dict(field=key,untagged=control.get(key),tagged=tagged.get(key)))
    required={(r['pattern']+'/'+r['unit'],view) for r in scope() for view in PREDICTORS}
    def pairs(run):
        out={}
        for row in run.get('verdicts',[]):
            if row['view'] not in PREDICTORS:continue
            key=row['unit'],row['view']
            if key in out:raise ValueError(f'duplicate parity verdict: {key}')
            out[key]=row['verdict']
        return out
    for key,before,after in compare_pairs(pairs(control),pairs(tagged),required):
        errors.append(dict(unit=key[0],view=key[1],untagged=before,tagged=after))
    if errors:raise ValueError('qualification parity failed: '+json.dumps(errors))
