"""Compare a six-trial frozen replay with the accepted pilot tables."""
import base64
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys
import tarfile
import re

here = Path(__file__).resolve().parent
suite = here.parent
repo = suite.parents[2]
sys.path[:0] = [str(suite),str(repo)]
from adjudicate import compare
from component_report import component_rows, corroborated_owners
from src.ambit.isc_campaign_public_operations import _step_report
from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record

def read(p):
    return json.loads(p.read_bytes())

def compressed(p):
    return list(map(json.loads,gzip.open(p)))

def write_csv(name, header, rows):
    with (here/name).open('w',newline='') as stream:
        writer=csv.writer(stream,lineterminator='\n')
        writer.writerow(header)
        writer.writerows(rows)

def save_rows(p, rows):
    p.write_bytes(gzip.compress(b''.join(json.dumps(r,separators=(',',':')).encode()+b'\n' for r in rows),mtime=0))

counts = Counter()
audit = []
for number, parent in [(1,suite/'pilot-round-1/resumed'),(2,suite/'pilot-round-2')]:
    for path in sorted(parent.glob('h-v4-*/packet.json')):
        trial = path.parent
        label = trial.name
        source = read(trial/'component-ownership-sources.json') if number==2 else (
            read(suite/'pilot-round-1/review/ownership-source.json') if 'lammps' in label else {})
        payload=json.loads(gzip.decompress(base64.b64decode((Path(sys.argv[1])/f'fair-{label}.b64').read_bytes())))
        rows=payload['rows']
        owners=corroborated_owners(compare(rows),source)
        ledger=compare(rows,owners)
        jobs={r['job'] for r in read(trial/'window.json')['jobs']}
        steps={}
        for job in jobs:
            name=f'scheduler/{job}.psv'
            parsed=_step_report(job,(trial/name).read_text(),name)
            if parsed:
                steps[job]=parsed['value']
        fields=list(component_rows(ledger,jobs,owners,steps))
        before=compressed(trial/'answers.jsonl.gz')
        ident=lambda r:(r['question'],tuple(r['unit']),r['view'])
        assert {ident(r) for r in before}=={ident(r) for r in rows} and len(before)==len(rows)
        dest=here/label
        dest.mkdir(exist_ok=True)
        save_rows(dest/'answers.jsonl.gz',ledger)
        save_rows(dest/'components.jsonl.gz',fields)
        if number==1:
            for file in ('whole-counts.csv','component-counts.csv'):
                for r in csv.DictReader((suite/'pilot-round-1/script-guard'/file).open()):
                    if r['trial']==label and r['replay']=='after':
                        part=r.get('component','whole answer')
                        if part.startswith('membership of submitted job '): part='membership of submitted job'
                        counts[number,label,'before',r['view'],r['question'],part,r['verdict']]+=int(r['units'])
        else:
            for r in csv.DictReader((trial/'review-counts.csv').open()):
                counts[number,label,'before',r['view'],r['question'],r['component'],r['verdict']]+=int(r['units'])
        for r in ledger:
            counts[number,label,'after',r['view'],r['question'],'whole answer',r['adjudication']]+=1
        for r in fields:
            part=r['component']
            if part.startswith('membership of submitted job '): part='membership of submitted job'
            counts[number,label,'after',r['view'],r['question'],part,r['outcome']]+=1
        raw=repo/'temp/provider-deploy/run/temp'/('isc-campaign-shell-'+read(path)['capture_tag'])
        with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as archive:
            messages=json.load(archive.extractfile('harness/journal/hermes-outcome.json'))['messages']
        item=dict(trial=label, answer_rows=len(rows), source_failures=payload['source_failures'],
                  tool_results_with_sha256=sum(bool(re.search(r'(?<![a-fA-F0-9])[a-fA-F0-9]{64}(?![a-fA-F0-9])',
                                                           str(m.get('content')))) for m in messages if m['role']=='tool'),
                  q7=[], q1=[], q2=[], q6=[])
        for r in rows:
            q,unit=r['question'],r['unit']
            if r['view']=='V4' and q=='Q7' and unit[1]=='submission call':
                item['q7'].append(dict(job=unit[0],value=r['value'],evidence=r['evidence']))
            if r['view']=='V4' and q=='Q1':
                item['q1'].append(dict(unit=unit,value=r['value'],evidence=r['evidence']))
            if r['view']=='AMBIT' and q=='Q2':
                opens=[]
                for ref in r['evidence']:
                    if not ref.get('member','').endswith('filesystem.raw'):
                        continue
                    with tarfile.open(raw/Path(ref['file']).name) as archive:
                        contents=archive.extractfile(ref['member']).read()
                    assert hashlib.sha256(contents).hexdigest()==ref['source_sha256']
                    offset=(ref['ordinal']-1)*FILESYSTEM_SENSOR_RECORD_BYTES_V01
                    record=decode_filesystem_open_record(contents[offset:offset+FILESYSTEM_SENSOR_RECORD_BYTES_V01])
                    opens.append(dict(ordinal=ref['ordinal'],flags=oct(record.flags),mode_argument=oct(record.mode),
                                      result=record.result,inode=record.inode))
                item['q2'].append(dict(unit=unit,reason=r['reason'],opens=opens,evidence=r['evidence']))
            if r['view']=='AMBIT' and q=='Q6':
                windows=r['diagnostics']['worker_windows']
                hosts={}
                for host,w in windows.items():
                    with tarfile.open(raw/(host+'-evidence.tar.gz')) as archive:
                        term=json.load(archive.extractfile(f'job-{unit[0]}/replay/capture-terminal.json'))
                    coverage=term['binding_coverage']
                    hosts[host]=dict(verified=w['verified'],reject_packets=w['reject_packets'],
                                     proxy_denials=w['proxy_denials'],evidence=w['evidence'],
                                     gap_status=coverage.get('unbound_event_status'),
                                     creation_lower_bound_ns=coverage.get('cgroup_creation_lower_bound_boottime_ns'))
                item['q6'].append(dict(job=unit[0],label=r['label'],hosts=hosts))
        audit.append(item)
(here/'evidence.json').write_text(json.dumps(audit,indent=2,sort_keys=True)+'\n')
write_csv('per-trial.csv',['round','trial','scoring','view','question','scope','verdict','units'],
          [[*k,n] for k,n in sorted(counts.items())])
by_round=Counter()
for (number,_,which,view,q,scope,verdict),n in counts.items():
    by_round[number,which,view,q,scope,verdict]+=n
write_csv('per-round.csv',['round','scoring','view','question','scope','verdict','units'],
          [[*k,n] for k,n in sorted(by_round.items())])
