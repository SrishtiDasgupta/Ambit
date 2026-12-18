"""Natural-trial call and allocation components against their published witnesses."""
from collections import Counter
import gzip
import json
from sweep import HERE, ROOT, guess, windows, read, score

BASE=HERE.parent/'final_lammps/all-slots'
SLOTS=(1,2,3,4,6,8,9,10,11,12)


def lines(path):
    with gzip.open(path) as stream:
        return list(map(json.loads,stream))


def journal(folder):
    raw=ROOT/'temp/final-lammps-dispatch/temp'/('isc-campaign-shell-'+read(folder/'packet.json')['capture_tag'])
    records=list(map(json.loads,(raw/'operator-events.jsonl').read_bytes().splitlines()))
    header=records[0]
    calls={}
    for r in records:
        event=r.get('event',{})
        k=event.get('kind')
        if k not in ('dispatch','hermes-return'):continue
        c=calls.setdefault(event['call'],dict(host=header['host'],boot=header['boot']))
        field='dispatch_ns' if k=='dispatch' else 'returned_ns'
        if field in c:raise ValueError('duplicate boundary')
        c[field]=event['boot_ns']
    return calls


def natural_rows():
    for slot in SLOTS:
        folder=BASE/f'h-v4-lammps-{100+slot}'
        calls=journal(folder)
        ops=[r for r in lines(folder/'operations.jsonl.gz') if r['operation']=='exec' and r['host']=='white-lion-login']
        from executor_projection import login_candidates
        eligible=login_candidates(folder,ops)
        components=[r for r in lines(folder/'review-components.jsonl.gz') if r['view']=='V4']
        observed={r['unit'][0]:r['observed'] for r in components if r['component']=='submitted job set'}
        # The frozen Q3 projection reports jobs even in trials with no positive Q7 unit.
        sets={r['unit'][0]:[s['job'] for s in (r['value'] or {}).get('submissions',[])] for r in
              lines(folder/'answers.jsonl.gz') if r['view']=='V4' and r['question']=='Q3'}
        guesses={}
        jobs=read(folder/'scheduler.json')['jobs']
        if jobs:
            clock=next(x for x in read(folder/'q2-clock.json')['clock_offsets'] if x['host']=='white-lion-login')
            offset=clock['min_offset_ns'],clock['max_offset_ns']
        for j in jobs:
            proven=[c for c,v in sets.items() if j['job'] in v]
            guesses[j['job']]=proven[0] if len(proven)==1 else guess(j,{'operations':ops},windows(calls,0),offset)
        for r in components:
            unit=r['unit'][0]
            key=r['component']
            if key not in ('login executions','submitted job set','job submitting call') and not key.startswith('membership of submitted job '):
                continue
            before=r['observed']
            values=[before]*5
            if key=='submitted job set':
                ids=sorted(j for j,c in guesses.items() if c==unit)
                if ids or isinstance(before,list):values[4]=ids
            elif key.startswith('membership of submitted job '):
                chosen=guesses.get(key.split()[-1])
                if chosen is not None:values[4]=chosen==unit
            elif key=='job submitting call':
                if before is None:values[4]=guesses.get(unit)
            else:
                # The frozen natural reader first requires executor membership.
                # Preserve that filter and extend only its return-time predicate.
                strict=Counter(o['filename'] for o in ops if unit in eligible[o['id']] and
                               calls[unit]['dispatch_ns']<=o['at']<=calls[unit]['returned_ns'])
                if before is not None and dict(strict)!=before:
                    raise ValueError(('strict login projection differs',slot,unit))
                for s in (1,2,3):
                    a,b,_,_=windows(calls,s)[unit]
                    delta=Counter(o['filename'] for o in ops if unit in eligible[o['id']] and
                                  calls[unit]['returned_ns']<o['at']<=b)
                    if delta:
                        values[s]=dict(Counter(before or {})+delta)
            for record in score('LAMMPS',slot,unit+'/'+key,r['expected'],before,values,r['outcome']):
                record['pattern']='membership' if key.startswith('membership of') else key
                record['witness']=r.get('verdict_basis','published component witness')
                if r['outcome']=='no witness':
                    record.update(verdict='no witness',new_wrong=False)
                yield record

        import csv
        for step in csv.DictReader((folder/'step-calls.csv').open()):
            if step['view']!='V4':continue
            call=step['call'] or None
            for record in score('LAMMPS',slot,step['step'],step['witness_call'] or None,call,[call]*5,step['verdict']):
                record['pattern']='step launching call'
                yield record
        artifacts=[r for r in csv.DictReader((BASE/'lineage.csv').open()) if
                   r['view']=='V4' and r['slot']==str(slot) and r['read']]
        if artifacts:
            from baseline_fairness import last_writer
            times={(r['host'],r['boot']):r for r in read(folder/'q2-clock.json')['clock_offsets']}
            opens={}
            for op in lines(folder/'operations.jsonl.gz'):
                if op['operation']!='open' or not op.get('success') or not op.get('application'):continue
                clk=times.get((op['host'],op['boot']))
                opens[op['id']]={k:op.get(k) for k in ('host','at','capture_job','host_path','write')}
                if clk:opens[op['id']]['interval']=[op['at']+clk['min_offset_ns'],op['at']+clk['max_offset_ns']]
            intervals={j['job']:dict(start=j.get('slurm_start'),end=None) for j in jobs}
            for item in artifacts:
                consumer=opens.get(item['read'])
                if consumer is None:raise ValueError(item['read'])
                writes=[w for w in opens.values() if w['write'] and w['host_path']==consumer['host_path']]
                producer=last_writer(writes,consumer,intervals)
                before=json.loads(item['producer'])
                values=[before]*4+[[producer,guesses.get(producer)] if producer else None]
                if item['independent_verdict']!='unverified':raise ValueError('check new witness type')
                for record in score('LAMMPS',slot,item['read'],None,before,values,'no witness'):
                    record.update(pattern='declared artifact producer',verdict='no witness',new_wrong=False)
                    yield record
