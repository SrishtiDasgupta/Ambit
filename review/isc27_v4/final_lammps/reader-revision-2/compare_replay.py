"""Publish the final Q3 overlay and compare every component with the original package."""
import base64
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / 'delegation_suite'))
from natural_login_reports import REFERENCE, field_basis
from adjudicate import compare
from component_report import component_rows, corroborated_owners


def table(path, columns, rows):
    with path.open('w', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(columns)
        writer.writerows(rows)


def run(package, encoded, out, extension=None, baseline=None):
    def previous(name):
        return [r for r in map(json.loads,gzip.open(package/name,'rt')) if r['question']=='Q3']

    out.mkdir(parents=True,exist_ok=True)
    before = previous('answers.jsonl.gz')
    compressed = base64.b64decode(encoded.read_bytes(),validate=True)
    after = json.loads(gzip.decompress(compressed))
    if [(r['unit'],r['view']) for r in before] != [(r['unit'],r['view']) for r in after]:
        raise ValueError('Replay denominator differs')
    original = previous('review-components.jsonl.gz')
    sources=json.loads((package/'component-ownership-sources.json').read_bytes())
    # Keep the allocation witnesses from every question, including Q7.
    prior_ledger=list(map(json.loads,gzip.open(package/'independent-checks.jsonl.gz','rt')))
    owners=corroborated_owners(prior_ledger,sources)
    jobs={j['job'] for j in json.loads((package/'window.json').read_bytes())['jobs']}
    if baseline:
        original=json.loads(gzip.decompress((baseline/'q3-components.json.gz').read_bytes()))
        stored=json.loads(gzip.decompress((baseline/'q3-answers.json.gz').read_bytes()))
        if [(r['unit'],r['view']) for r in stored] != [(r['unit'],r['view']) for r in after]:
            raise ValueError('Frozen Q3 denominator differs')
        prior_ledger=compare(stored,owners)
    if extension:
        pins=json.loads(extension.read_bytes())
        if hashlib.sha256((here.parents[1]/'delegation_suite/adjudicate.py').read_bytes()).hexdigest()!=pins['adjudicator']:
            raise ValueError('Q3 adjudicator freeze mismatch')
    adjudicated=compare(after,owners,jobs if extension else None)
    revised=list(component_rows(adjudicated,jobs,owners))
    def verdicts(components,ledger):
        result={(r['view'],r['unit'][0],r['component']):r['outcome'] for r in components}
        for r in ledger:
            if r['question']=='Q3':
                result[r['view'],r['unit'][0],'whole answer']=r['adjudication']
                result[r['view'],r['unit'][0],'agreement']=r['agreement']
        return result
    old,new=verdicts(original,prior_ledger),verdicts(revised,adjudicated)
    changes=[]
    counts=Counter()
    for key in sorted(old.keys() | new.keys()):
        left,right=old.get(key,'absent'),new.get(key,'absent')
        counts[key[0],key[2],left,'before']+=1
        counts[key[0],key[2],right,'after']+=1
        if left!=right:
            changes.append((*key,left,right))
    table(out/'changed-verdicts.csv',['view','call','component','before','after','login_verdict_basis'],
          [(*row,field_basis(row[2])) for row in changes])
    table(out/'counts.csv',['view','component','verdict','before','after','login_verdict_basis'],
          ((*key,counts[key+('before',)],counts[key+('after',)],field_basis(key[1])) for key in sorted({k[:3] for k in counts})))
    for row in after:
        row['login_verdict_basis']=REFERENCE
        for field in row.get('witness_checks',[]):
            if field_basis(field['field']):
                field['verdict_basis']=REFERENCE
    for row in revised:
        if field_basis(row['component']):
            row['verdict_basis']=REFERENCE
    (out/'q3-answers.json.gz').write_bytes(gzip.compress(json.dumps(after).encode(),mtime=0))
    (out/'q3-components.json.gz').write_bytes(gzip.compress(json.dumps(revised).encode(),mtime=0))
    pins={'slot':package.name,'reader_freeze':'ac01804b','base_normalizer':'65c8bdfe',
          'inputs':{},'outputs':{}}
    if extension:
        pins['extension_sha256']=hashlib.sha256(extension.read_bytes()).hexdigest()
    if baseline:
        pins['baseline_provenance_sha256']=hashlib.sha256((baseline/'provenance.json').read_bytes()).hexdigest()
    for path in (package/'packet.json',package/'answers.jsonl.gz',package/'review-components.jsonl.gz',
                 package/'independent-checks.jsonl.gz',package/'window.json',package/'component-ownership-sources.json',
                 here/'overlay.json'):
        pins['inputs'][path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ('q3-answers.json.gz','q3-components.json.gz','counts.csv','changed-verdicts.csv'):
        pins['outputs'][name]=hashlib.sha256((out/name).read_bytes()).hexdigest()
    (out/'provenance.json').write_text(json.dumps(pins,indent=2)+'\n')


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
