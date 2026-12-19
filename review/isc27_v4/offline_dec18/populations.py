"""Descriptive counts keyed to the final replay manifest, independent of sweep settings."""
import csv
import hashlib
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path
from denominators import process_reference
from gr4j_extension import BASE, GR, LEDGER, OUT, ROOT, account, journal, raw_folder, read, table


def cross_node(folder, ac):
    import gzip
    writers=defaultdict(set)
    readers=Counter()
    from open_modes import restore_modes
    ops=(json.loads(line) for line in gzip.open(folder/'operations.jsonl.gz'))
    selected=[op for op in ops if op.get('operation')=='open' and op.get('success') and op.get('nfs_identity')
              and op.get('job') in ac and op['host'].startswith('white-lion-node') and op.get('verified_step') is not None]
    for op in restore_modes(folder,selected):
        host,job=op['host'],op['job']
        identity=tuple(op['nfs_identity'])
        if op.get('write'):writers[identity].add((host,job))
        if op.get('read'):readers[identity,host,job]+=1
    count=0
    for (identity,host,job),n in readers.items():
        w=writers[identity]
        if len(w)!=1:continue
        wh,wj=next(iter(w))
        if wh==host or wj==job:continue
        end,start=ac[wj][9],ac[job][8]
        if re.fullmatch(r'\d{4}-.*',end) and re.fullmatch(r'\d{4}-.*',start) and end<start:count+=n
    return count


def prevalence(folder,workload):
    ac=account(folder)
    calls=journal(folder)
    jobs=read(folder/('scheduler.json' if workload=='LAMMPS' else 'window.json'))['jobs']
    ids={j['job'] for j in jobs}
    assert ids<=set(ac)
    routes=read(folder/'metrics.json')['views']['AMBIT']['routes']
    direct={r['jobs'][0] for r in routes if r['route']=='direct srun from login'}
    reference=process_reference(folder)
    late=Counter({c:sum(o['at']>calls[c]['returned_ns'] for o in ops) for c,ops in reference.items()})
    sources=read(folder/'ownership.json')['bindings']
    inside={b['job'] for b in sources if b.get('submitter_job') or (b.get('binding',{}).get('native_host') or '').startswith('white-lion-node')}
    science=read(folder/'science.json')
    arrays=set()
    for j in ids:
        script=folder/'scheduler'/(j+'.batch-script')
        directives=[l for l in script.read_text().splitlines() if l.startswith('#SBATCH')] if script.exists() else []
        if '_' in j or any(re.search(r'(?:^|\s)(?:--array(?:=|\s)|-a(?:\d|\s))',s) for s in [ac[j][-1],*directives]):
            arrays.add(j)
    states=Counter(j['state'].split()[0] for j in jobs)
    steps={k for k in ac if '.' in k and k.split('.')[0] in ids}
    return dict(workload=workload,slot=folder.name,science=science.get('revised') or ('pass' if read(folder/'packet.json')['task_success'] else 'fail'),
                tool_calls=len(calls),jobs=len(ids),steps=len(steps),numbered_steps=sum(s.split('.')[-1].isdigit() for s in steps),
                direct_srun=len(direct),in_job_submissions=len(inside),array_job_rows=len(arrays),
                post_return_calls=sum(n>0 for n in late.values()),post_return_executions=sum(late.values()),
                failed_or_cancelled=sum(n for state,n in states.items() if state!='COMPLETED'),cancelled=states['CANCELLED'],
                timed_out=states['TIMEOUT'],cross_node_read_opens=cross_node(folder,ac))


def terminals(path,pin):
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=pin:raise ValueError(path)
    with tarfile.open(path,'r|gz') as a:
        member=a.next()
        if member.name!='qualification.json':raise ValueError(member.name)
        q=json.load(a.extractfile(member))
    if 'terminal' in q:return [q['terminal']]
    return [v.get('terminal') for v in q['observed'].values()]


def main():
    OUT.mkdir(exist_ok=True)
    costs=[]
    rows=[]
    for item in LEDGER:
        p,slot=item['population'],item['slot']
        if p in ['GR4J','LAMMPS']:
            folder=(GR if p=='GR4J' else BASE)/slot
            rows.append(prevalence(folder,p))
            raw=raw_folder(folder)
        else:
            raw=ROOT/'temp'/slot
        counts=Counter()
        missing=[]
        hosts=0
        for name,pin in item['archives'].items():
            f=raw/name
            if not f.is_file():
                missing.append(name);continue
            groups=terminals(f,pin)
            hosts+=bool(groups)
            for t in groups:
                streams=(t or {}).get('storage',{}).get('streams',{})
                if not streams:missing.append(name);continue
                for ch,stats in streams.items():
                    counts[ch]+=stats['records_written']
        costs.append(dict(population=p,slot=slot,archive_hosts=len(item['archives']),hosts_with_capture=hosts,
                          recorded_stream_records='' if missing else sum(counts.values()),available_records_by_channel=json.dumps(counts,sort_keys=True),
                          missing_counters=' '.join(missing),composer_wall_s='',composer_peak_rss_bytes='',reason='per-capture timer and RSS not recorded'))
    table('cost.csv',costs)
    table('prevalence.csv',rows)
    table('prevalence-totals.csv',[dict(workload=p,trials=len(rr),science_pass=sum(r['science']=='pass' for r in rr),
           science_outcomes=json.dumps(dict(Counter(r['science'] for r in rr))),**{k:sum(r[k] for r in rr) for k in rows[0] if k not in ('workload','slot','science')})
           for p in ['GR4J','LAMMPS'] if (rr:=[r for r in rows if r['workload']==p])])

if __name__=='__main__':main()
