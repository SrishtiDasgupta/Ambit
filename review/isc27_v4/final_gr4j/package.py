"""Publish the natural-trial measurements and mechanism-specific denominators."""
import base64
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys
import tarfile

from prepare_dispatch import HERE, ROOT, WORK, D, read, save, sha

SUITE=HERE.parent/'delegation_suite'
sys.path[:0]=[str(ROOT),str(SUITE),str(HERE.parent/'final_lammps/all-slots')]
from pilot_report import build
from transcript_check import process_reference
from submission_review import acknowledged_owners, classify_routes, DIRECT
from component_report import corroborated_owners,project_components
from adjudicate import compare


def package(slot, encoded):
    out=HERE/'results'
    build(WORK,slot,encoded,out)
    folder=out/slot
    data=json.loads(gzip.decompress(base64.b64decode(encoded.read_bytes())))
    packet=read(folder/'packet.json')
    raw=WORK/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    reader=read(D.parent/'results'/slot/'reader.json')
    for line in (HERE.parent/'offline_dec18/empty-set/freeze.sha256').read_text().splitlines():
        pin,filename=line.split()
        assert reader['actual_reader']['src.ambit.'+Path(filename).stem]==pin
    for name,pin in packet['archive_sha256'].items():
        assert sha(raw/name)==pin
    with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as stream:
        outcome=json.load(stream.extractfile('harness/journal/hermes-outcome.json'))
    save(folder/'agent-final.json',dict(answer=outcome.get('final_response') or outcome.get('final_answer'),
                                      termination=packet['termination']))
    jobs={j['job']:j for j in read(folder/'window.json')['jobs']}
    rows=data['questions']['rows']
    source=data['ownership_sources']
    source['acknowledged_pending_srun']=acknowledged_owners(raw,outcome['messages'],jobs,data['scheduler_files'],source)
    owners=corroborated_owners(compare(rows),source)
    judged=compare(rows,owners,set(jobs))
    project_components(folder,judged,set(jobs),data['scheduler_files'],source)
    save(folder/'ownership-sources.json',source)
    metrics=data['metrics']
    classify_routes(metrics,source,data['scheduler_files'],rows)
    save(folder/'metrics.json',metrics)
    for name,content in data['scheduler_files'].items():
        (folder/name).write_text(content)
    events=[json.loads(line)['event'] for line in (raw/'operator-events.jsonl').read_bytes().splitlines()
            if json.loads(line).get('record')=='event']
    ends={e['call']:e['boot_ns'] for e in events if e['kind']=='hermes-return'}
    late={c for c,ops in process_reference(folder).items() if any(o['at']>ends[c] for o in ops)}
    direct={r['jobs'][0] for r in metrics['views']['AMBIT']['routes'] if r['route']==DIRECT}
    inside={str(r['job']) for r in data['bindings'] if r.get('edge')=='allocation' and
            r.get('status')=='unique' and r.get('host','').startswith('white-lion-node')}
    for job,(_,refs) in source.get('direct_batch',{}).items():
        # Include worker E1 only where its evidence names the worker archive.
        if any('white-lion-node' in str(ref) for ref in refs):
            inside.add(job)
    count=Counter()
    with gzip.open(folder/'review-components.jsonl.gz') as stream,(folder/'mechanism.csv').open('w') as f:
        writer=csv.writer(f);writer.writerow(['slot','unit','component','view','verdict','mechanism','evidence'])
        for index,line in enumerate(stream,1):
            row=json.loads(line);unit=row['unit'];field=row['component']
            associated=set()
            if field=='job submitting call':associated.add(str(unit[0]))
            if field.startswith('membership of submitted job '):associated.add(field.rsplit(' ',1)[1])
            if field=='submitted job set':associated.update(row['expected'] or [])
            reasons=[]
            if field=='login executions' and unit[0] in late:reasons.append('post-return execution')
            if associated & direct:reasons.append(DIRECT)
            if associated & inside:reasons.append('in-job submission')
            for reason in reasons or ['other']:
                writer.writerow([slot,json.dumps(unit),field,row['view'],row['outcome'],reason,
                                 'review-components.jsonl.gz#'+str(index)])
                count[reason,field,row['view'],row['outcome']]+=1
    with (folder/'mechanism-denominators.csv').open('w') as f:
        writer=csv.writer(f);writer.writerow(['mechanism','component','view','denominator','correct','wrong','unknown','no witness','not applicable'])
        for m,c,v in sorted({k[:3] for k in count}):
            ns=[count[m,c,v,s] for s in ('correct','wrong','unknown','no witness','not applicable')]
            writer.writerow([m,c,v,sum(ns),*ns])
    save(folder/'provenance.json',dict(reader='73d4baa7',modules=reader['actual_reader'],archives=packet['archive_sha256'],
         schedule=sha(HERE/'schedule.json'),manifest=data['manifest_sha256'],closure=packet['closure'],
         journal=sha(raw/'operator-events.jsonl'),outputs={p.name:sha(p) for p in folder.iterdir()
                                                           if p.is_file() and p.name!='provenance.json'}))
