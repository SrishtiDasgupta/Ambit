"""Enumerate every requested adverse component judgment without guessing a cause."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from build_review import HERE,WORK,read,write_csv
from submission_review import DIRECT
from transcript_check import process_reference


def collect(folder,index):
    source=read(folder/'ownership-sources.json')
    packet=read(folder/'packet.json')
    raw=WORK/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    journal=[json.loads(line) for line in (raw/'operator-events.jsonl').read_bytes().splitlines()]
    events=defaultdict(dict)
    for e in journal:
        if e['record']=='event':
            v=e['event']
            events[v.get('call')][v['kind']]=v
    reference=process_reference(folder)
    direct=set()
    for r in read(folder/'metrics.json')['views']['AMBIT']['routes']:
        if r['route']==DIRECT: direct.add(r['jobs'][0])
    answers={(r['view'],r['unit'][0]):r for r in map(json.loads,gzip.open(folder/'answers.jsonl.gz')) if r['question']=='Q3'}
    result=[]
    calls={}
    for i,r in enumerate(map(json.loads,gzip.open(folder/'review-components.jsonl.gz')),1):
        field=r['component']
        if field=='submitted job set' and r['view']=='AMBIT':
            calls[r['unit'][0]]=(r['expected'],r['outcome'])
        if r['view'] not in ('V4','AMBIT') or r['outcome'] not in ('wrong','unknown'):continue
        if not (field.startswith('membership of submitted job ') or field in ('login executions','submitted job set','job submitting call')):continue
        call=r['unit'][0]
        ptr=f'{folder.name}/review-components.jsonl.gz#line={i}'
        detail=''
        if field=='login executions':
            end=events[call].get('hermes-return')
            post=[e for e in reference.get(call,[]) if end and e['at']>end['boot_ns']]
            diff=Counter(r['expected'] or {})-Counter(r['observed'] or {})
            if post and Counter(e['filename'] for e in post)==diff:
                reason='post-return execution'
                detail=f"{len(post)} missed executions after return seq {end['seq']}; first record {post[0]['id']}"
            else:
                reason='other: login execution multiplicity or missing execution evidence'
                detail=f'expected {sum((r["expected"] or {}).values())}, reported {sum((r["observed"] or {}).values())}; {len(post)} reference executions after return'
        else:
            if field.startswith('membership'):
                implicated={field.split()[-1]}
            elif field=='job submitting call':
                implicated={str(r['unit'][0])}
            else:
                value=answers[r['view'],call]['value'] or {}
                implicated=set(value.get('possible_jobs',[])) | (set(r['expected'] or [])^set(r['observed'] or []))
            pending=set(source.get('acknowledged_pending_srun',{}))
            if field=='submitted job set' and r['view']=='AMBIT' and implicated & pending:
                reason='other: srun allocation cancelled before grant; no receipt path'
                detail='possible jobs '+', '.join(sorted(implicated & pending))
            elif implicated & direct:
                reason=DIRECT
                detail='jobs '+', '.join(sorted(implicated))+('; frozen view marks the set partial' if field=='submitted job set' and r['observed'] is None else '; no unique submission credited by this view')
            else:
                reason='other: no complete job set or unique job-to-call match in this view'
                detail='jobs '+', '.join(sorted(implicated))
        result.append((index,json.dumps(r['unit']),field,r['view'],r['outcome'],reason,detail,ptr))
    for i,r in enumerate(csv.DictReader((folder/'step-calls.csv').open()),2):
        if r['view'] not in ('V4','AMBIT') or r['verdict'] not in ('wrong','unknown'):continue
        job=r['step'].split('.')[0]
        reason=DIRECT if job in direct else 'other: scheduler step has no unique launching call in this view'
        result.append((index,json.dumps([r['step']]),'step launching call',r['view'],r['verdict'],reason,
                       'reported '+(r['call'] or 'unknown')+', witness '+(r['witness_call'] or 'unknown'),
                       f'{folder.name}/step-calls.csv#line={i}'))
    return result,calls


def publish():
    records=[]
    for trial in csv.DictReader((HERE/'trials.csv').open()):
        if trial['population']!='scheduled':continue
        index=int(trial['slot'])
        folder=HERE/f'h-v4-lammps-{100+index}'
        result,calls=collect(folder,index)
        records.extend(result)
        if index==11:
            assert len(calls)==104
            owners=read(folder/'ownership-sources.json')['acknowledged_pending_srun']
            assert set(owners)=={'17038','17039'}
            write_csv(HERE/'slot11-no-witness.csv',['call','before','after_AMBIT','expected_jobs','original_missing_ownership','new_witness'],
                [(call,'no witness',verdict,json.dumps(jobs),'17038 and 17039; trial-wide all-owners prerequisite',
                  folder.name+'/ownership-sources.json#acknowledged_pending_srun') for call,(jobs,verdict) in sorted(calls.items())])
    write_csv(HERE/'mechanism.csv',['slot','unit','component','view','verdict','mechanism','detail','evidence'],records)
