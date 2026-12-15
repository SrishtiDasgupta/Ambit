"""Aggregate trial-level rows, preserving the replacement, missing units and source limits."""
from collections import Counter
import csv
import gzip
from datetime import datetime
import json
from pathlib import Path
import re
from build_review import HERE, BASE, TEMP, digest, read, save, write_csv


def duration(a,b):
    if a in (None,'None','Unknown') or b in (None,'None','Unknown'):
        return None
    return (datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds()


def aggregate():
    table=[]
    counts=Counter()
    aggregate_files={}
    timing=[]
    routes=[]
    lineage=[]
    scopes=[]
    exclusivity=[]
    all_jobs=[]
    step_inventory=[]
    differences=[]
    agreement_counts=Counter()
    lineage_text=read(TEMP/'final-layout-info.json')
    for n in range(1,13):
        slot=f'h-v4-lammps-{100+n}'
        folder=HERE/slot
        prov=read(folder/'provenance.json')
        for name,sha in prov['outputs'].items():
            if digest(folder/name)!=sha: raise ValueError(f'{slot}: {name}')
        packet=read(folder/'packet.json') if (folder/'packet.json').is_file() else {}
        group={'campaign':'ordinary','multi-step':'multi-step'}[prov['launch']['population']]
        pop='deviation' if n in (5,7) else 'scheduled'
        science=read(folder/'science.json')
        check=science['check']
        jobs=read(folder/'scheduler.json')['jobs']
        stops=packet.get('stop_events',['failed login capture closure'])
        passed=sum(j['state']=='COMPLETED' for j in jobs)
        cov=all(x['complete'] for x in packet['closure'].values()) if packet else False
        table.append((n,group,pop,len(jobs),passed,science['revised'],check.get('reason') or ', '.join(check.get('missing',[])) or '',cov,prov['analysis_status'],json.dumps(stops)))
        for j in jobs:
            all_jobs.append((n,pop,j['job'],j['state'],j['exit_code'],j.get('submit'),j.get('eligible'),j.get('slurm_start'),j.get('nodes'),json.dumps(j.get('submission_time_limit')),j.get('time_limit_raw')))
        for host,ar in sorted(prov['capture'].items()):
            scopes.append((n,host,ar['sha256'],len(ar['scopes']),sum(s['closed'] for s in ar['scopes']),sum(bool(s['sidecar_sha256']) for s in ar['scopes'])))
        for j in read(folder/'timing.json'):
            for host,d in (j['nodes'] or {'':{}}).items():
                release=d.get('release')
                delta=lambda v:(v-release)/1e9 if v is not None and release is not None else None
                gate=(release-d['entry'])/1e9 if release and d.get('entry') is not None else None
                timing.append((n,j['job'],host,j['state'],duration(j['submit'],j['eligible']),duration(j['eligible'],j['start']),d.get('disposition'),gate,delta((d.get('first_batch') or {}).get('ns')),delta((d.get('first_numbered_task') or {}).get('ns'))))
        if n>=6:
            candidates=[p for p in (BASE/'exclusivity/ledgers').glob(slot+'*') if (p/'released').is_file()]
            d=max(candidates,key=lambda x:(x/'released').read_text())
            new=[]
            for f in sorted(d.glob('end-*.json')):
                for e in read(f)['auth']:
                    if 'session opened' in e['message'].lower() or 'new session' in e['message'].lower():
                        new.append(dict(host=read(f)['host'],**{k:e.get(k) for k in ('at','source','pid','command')}))
            exclusivity.append(dict(trial=n,label=d.name,start_ns=(d/'start-ns').read_text(),released=(d/'released').read_text().strip(),
              end_queue=(d/'end-queue.txt').read_text().splitlines(),reservation_jobs=[r.split('|')[0] for r in (d/'accounting.psv').read_text().splitlines()],sessions=new))
        recorded={}
        step_rows=folder/'step-calls.csv'
        if step_rows.exists():
            with step_rows.open() as stream:
                for record in csv.DictReader(stream):
                    key=(record['view'],record['step'])
                    if key in recorded and recorded[key]!=record:
                        raise ValueError(f'Conflicting step answers: {slot} {key}')
                    recorded[key]=record
        for line in read(folder/'scheduler.json')['steps']:
            step,_,state,*_=line.split('|')
            if not re.fullmatch(r'[0-9]+\.[0-9]+',step):
                continue
            for view in ('V1','V2','V3','V4','AMBIT'):
                record=recorded.get((view,step),{})
                step_inventory.append((n,pop,step,state,view,record.get('call'),record.get('witness_call'),
                    record.get('verdict','unavailable' if n==7 else 'no step-call verdict emitted')))
        if n==7:continue
        if pop=='scheduled':
            filename='v4-parser-changes'
            with (folder/(filename+'.csv')).open() as stream:
                report=csv.reader(stream)
                header=next(report)
                aggregate_files.setdefault('v4-changed-verdicts',(header,[]))[1].extend([[n,pop,*r] for r in report])
        paired={}
        with gzip.open(folder/'independent-checks.jsonl.gz','rt') as stream:
            for line in stream:
                row=json.loads(line)
                if row['view'] in ('AMBIT','V4'):
                    paired.setdefault((row['question'],json.dumps(row['unit'])),{})[row['view']]=row
        for (q,unit),pair in paired.items():
            a,v=pair['AMBIT'],pair['V4']
            has_a=a['label'] in ('resolved','declared')
            has_v=v['label'] in ('resolved','declared')
            if has_a and has_v:
                kind='agree' if a['value']==v['value'] else 'conflict'
            elif has_a or has_v:
                kind='AMBIT only' if has_a else 'V4 only'
            else:
                kind='neither supplies a resolved answer'
            agreement_counts[n,pop,q,kind]+=1
            if kind=='conflict':
                differences.append((n,pop,q,unit,a['adjudication'],v['adjudication'],
                    json.dumps(a['fields'],separators=(',',':')),json.dumps(v['fields'],separators=(',',':'))))
        with (folder/'review-counts.csv').open() as f:
            for r in csv.DictReader(f):
                counts[pop,group,r['view'],r['question'],r['component'],r['verdict'],r['login_verdict_basis']]+=int(r['units'])
        for name in ['execution-disagreements','q5','unattributed','step-calls','review-counts']:
            with (folder/(name+'.csv')).open() as f:
                rows=csv.reader(f)
                head=next(rows)
                h,allrows=aggregate_files.setdefault(name,(head,[]))
                assert h==head
                allrows.extend([[n,pop,*r] for r in rows])
        for view,v in read(folder/'metrics.json')['views'].items():
            for r in v['routes']:
                routes.append((n,pop,view,r['route'],json.dumps(r['jobs']),r['verdict'],json.dumps(r['components'])))
            if group!='multi-step':continue
            for artifact,edges in v.get('declared_artifacts',{}).items():
                for e in edges:
                    source=lineage_text.get(slot,{})
                    if e.get('read') and source and any(artifact in x[k] for x in source.values() for k in ('script','submit')):
                        raise ValueError(f'Requires independent scheduler evidence review for {slot}: {artifact}')
                    reason=('stored scripts and SubmitLines omit the artifact' if source else 'no independent script pair established')
                    lineage.append((n,pop,view,artifact,e.get('read'),e.get('write'),json.dumps(e.get('producer')),json.dumps(e.get('consumer')),'unverified' if e.get('read') else 'no consumer read',reason if e.get('read') else ''))
    write_csv(HERE/'trials.csv',['slot','workflow','population','account_jobs','jobs_completed','science','checker_detail','all_six_closure_checks','attribution','stop_events'],table)
    write_csv(HERE/'aggregate-verdicts.csv',['population','workflow','view','question','component','verdict','count','login_verdict_basis'],[(*k[:-1],v,k[-1]) for k,v in sorted(counts.items())])
    write_csv(HERE/'timing.csv',['slot','job','host','state','submit_to_eligible_s','eligible_to_start_s','gate','entry_to_release_s','release_to_batch_task_s','release_to_application_task_s'],timing)
    write_csv(HERE/'jobs.csv',['slot','population','job','state','exit','submit','eligible','allocation_start','nodes','requested_assigned_ceiling_minutes','effective_minutes'],all_jobs)
    write_csv(HERE/'routes.csv',['slot','population','view','route','jobs','verdict','components'],routes)
    write_csv(HERE/'lineage.csv',['slot','population','view','artifact','read','write','producer','consumer','independent_verdict','reason'],lineage)
    write_csv(HERE/'archives.csv',['slot','archive','sha256','captured_scopes','closed_scopes','sealed_NFS_sidecars'],scopes)
    save(HERE/'reservation-checks.json',exclusivity)
    for name,(header,records) in aggregate_files.items():
        write_csv(HERE/(name+'.csv'),['slot','population',*header],records)
    write_csv(HERE/'agreement.csv',['slot','population','question','AMBIT_vs_V4','units'],[(*k,v) for k,v in sorted(agreement_counts.items())])
    write_csv(HERE/'conflicts.csv',['slot','population','question','unit','AMBIT_verdict','V4_verdict','AMBIT_field_witnesses','V4_field_witnesses'],differences)
    write_csv(HERE/'step-inventory.csv',['slot','population','step','state','view','reported_call','witness_call','verdict'],step_inventory)
    q5_group={}
    for rec in aggregate_files['q5'][1]:
        slot,pop,view,job,category,label,measurements=rec
        key=(pop,view,category)
        tally=q5_group.setdefault(key,Counter())
        measure=json.loads(measurements)
        if isinstance(measure,dict) and isinstance(measure.get('raw'),int):
            tally['supplied_job_units']+=1
            for metric in ('raw','failed_raw','distinct','failed_distinct'):
                if isinstance(measure.get(metric),int):tally[metric]+=measure[metric]
        else:
            tally['other_job_units']+=1
    fields=('supplied_job_units','other_job_units','raw','failed_raw','distinct','failed_distinct')
    write_csv(HERE/'q5-category-summary.csv',['population','view','category',*fields],
        [(*k,*[v[f] if f in fields[:2] or v['supplied_job_units'] else None for f in fields]) for k,v in sorted(q5_group.items())])
    write_csv(HERE/'deviations.csv',['slot','population','replacement_slot','reason','science'],[(5,'multi-step',11,'External control 16996–17001 under the observed UID during the trial',table[4][5]),(7,'multi-step',12,'Login capture closure failed',table[6][5])])


if __name__=='__main__':
    aggregate()
    from mechanism import publish
    publish()
