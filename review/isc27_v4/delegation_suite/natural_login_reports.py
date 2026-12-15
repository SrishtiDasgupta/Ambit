"""Public presentation of natural login Q3 verdicts, including earlier immutable packages."""
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys

from login_evaluation import REFERENCE


def field_basis(field):
    return REFERENCE if field in ('login executions','login executions (image multiplicities)','whole answer','agreement') else ''


def publish_natural(root,out):
    inputs=sorted([*root.rglob('review-components.jsonl.gz'),*root.rglob('q3-components.json.gz')])
    inputs+=sorted(p for p in root.rglob('answers.jsonl.gz') if not (p.parent/'review-components.jsonl.gz').exists())
    rows=[]
    pins={}
    for path in inputs:
        name=str(path.relative_to(root))
        with gzip.open(path,'rt') as f:
            data=json.load(f) if path.name.startswith('q3-') else map(json.loads,f)
            for record in data:
                if record['question']!='Q3':
                    continue
                if record.get('component')=='login executions':
                    rows.append([name,record['view'],record['unit'][0],record['outcome'],REFERENCE])
                for field in record.get('fields',[]):
                    if field['field']=='login executions (image multiplicities)':
                        rows.append([name,record['view'],record['unit'][0],field['outcome'],REFERENCE])
        pins[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    out.mkdir(parents=True,exist_ok=True)
    stream=io.StringIO()
    w=csv.writer(stream,lineterminator='\n')
    w.writerow(['population_output','view','call','verdict','verdict_basis'])
    w.writerows(rows)
    (out/'natural-login-verdicts.csv.gz').write_bytes(gzip.compress(stream.getvalue().encode(),mtime=0))
    counts=Counter((source,view,verdict) for source,view,_,verdict,_ in rows)
    with (out/'natural-login-counts.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['population_output','view','verdict','count','verdict_basis'])
        for key,n in sorted(counts.items()):
            w.writerow([*key,n,REFERENCE])
    (out/'source-hashes.json').write_text(json.dumps(pins,indent=2)+'\n')


if __name__=='__main__':
    publish_natural(*map(Path,sys.argv[1:]))
