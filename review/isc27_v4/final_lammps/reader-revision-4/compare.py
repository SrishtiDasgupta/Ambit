"""Compare replay results against each slot's last published answer and artifact tables."""
import csv
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent

def load(path):
    if path.suffix == '.gz':
        with gzip.open(path,'rt') as stream:
            return json.load(stream)
    return json.loads(path.read_bytes())

def row_key(row):
    return json.dumps([row['question'],row['unit'],row['view']], separators=(',',':'))

def endpoints(doc):
    return {(view, artifact, edge['read']): edge
            for view, result in doc['views'].items()
            for artifact, edges in result.get('declared_artifacts', {}).items()
            for edge in edges if edge['read']}

def main():
    differences = []
    summaries = []
    for index in range(1,6):
        slot = f'h-v4-lammps-{100+index}'
        new = HERE/slot
        previous = BASE/'results'/slot
        after = {row_key(row):row for row in load(new/'answers.json.gz')}
        if not (previous/'answers.jsonl.gz').is_file():
            summaries.append((slot,len(after),'no previous score',None))
            continue
        with gzip.open(previous/'answers.jsonl.gz','rt') as stream:
            old = {row_key(row):row for row in map(json.loads,stream) if row['question'] != 'Q3'}
        q3 = BASE/'reader-revision-3/slot-1' if index == 1 else previous/'final-q3'
        old.update({row_key(r):r for r in load(q3/'q3-answers.json.gz')})
        count = 0
        for key in sorted(old.keys() | after.keys()):
            fields = ('label','outcome','agreement','value')
            a,b = [{f:side[key].get(f) for f in fields} if key in side else None for side in (old,after)]
            if a != b:
                differences.append(dict(slot=slot,table='question',key=key,before=a,after=b))
                count += 1
        old_metrics=BASE/'reader-revision-1/metrics.json' if index == 1 else previous/'metrics.json'
        a,b = [endpoints(load(p)) for p in (old_metrics,new/'metrics.json.gz')]
        for k in sorted(a.keys() | b.keys()):
            fields=('producer','consumer','write','producer_job_witness','producer_call_witness','consumer_job_witness','consumer_call_witness')
            x,y=[{f:side[k].get(f) for f in fields} if k in side else None for side in (a,b)]
            if x != y:
                differences.append(dict(slot=slot,table='lineage',key=k,before=x,after=y))
        summaries.append((slot,len(after),count,sum(d['slot']==slot and d['table']=='lineage' for d in differences)))
    (HERE/'changed-verdicts.json').write_text(json.dumps(differences,indent=2)+'\n')
    with (HERE/'comparison.csv').open('w') as stream:
        writer=csv.writer(stream)
        writer.writerow(['slot','scored_rows','changed_answers','changed_lineage_reads'])
        writer.writerows(summaries)

if __name__ == '__main__':
    main()
