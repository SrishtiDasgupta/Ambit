"""Compare a six-trial frozen replay with the accepted pilot tables."""
import base64
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
suite = here.parent
repo = suite.parents[2]
sys.path[:0] = [str(suite),str(repo)]
from adjudicate import compare
from component_report import component_rows, corroborated_owners
from src.ambit.isc_campaign_public_operations import _step_report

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
for number, parent in [(1,suite/'pilot-round-1/resumed'),(2,suite/'pilot-round-2')]:
    for path in sorted(parent.glob('h-v4-*/packet.json')):
        trial = path.parent
        label = trial.name
        source = read(trial/'component-ownership-sources.json') if number==2 else (
            read(suite/'pilot-round-1/review/ownership-source.json') if 'lammps' in label else {})
        payload=json.loads(gzip.decompress(base64.b64decode((Path(sys.argv[1])/f'pathpin-{label}.b64').read_bytes())))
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

        baseline=suite/'fairness-freeze'/label
        for which, answers, components in [('before',compressed(baseline/'answers.jsonl.gz'),compressed(baseline/'components.jsonl.gz')),('after',ledger,fields)]:
            for r in answers:
                counts[number,label,which,r['view'],r['question'],'whole answer',r['adjudication']]+=1
            for r in components:
                part=r['component']
                if part.startswith('membership of submitted job '): part='membership of submitted job'
                counts[number,label,which,r['view'],r['question'],part,r['outcome']]+=1
        assert not payload['source_failures']
write_csv('per-trial.csv',['round','trial','scoring','view','question','scope','verdict','units'],
          [[*k,n] for k,n in sorted(counts.items())])
by_round=Counter()
for (number,_,which,view,q,scope,verdict),n in counts.items():
    by_round[number,which,view,q,scope,verdict]+=n
write_csv('per-round.csv',['round','scoring','view','question','scope','verdict','units'],
          [[*k,n] for k,n in sorted(by_round.items())])
