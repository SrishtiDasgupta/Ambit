"""Compare the sealed-input replay with the published ten-slot LAMMPS population."""
import csv
import gzip
import json
from pathlib import Path
from freeze import HERE, REPO


def unpack(path):
    with gzip.open(path) as stream:
        return json.load(stream)


def keyed(rows):
    by_key = {(r['question'], json.dumps(r['unit']),r['view']):r for r in rows}
    if len(by_key)!=len(rows):
        raise ValueError('duplicate verdict coordinate')
    return by_key


def main():
    report = []
    changes = []
    pins = json.loads((HERE/'submitline-pins.json').read_bytes())
    for slot in (1,2,3,4,6,8,9,10,11,12):
        name = f'h-v4-lammps-{100+slot}'
        prior = REPO/'temp/final-reviews'/name
        new = REPO/'temp/submitline-replay'/name
        published = HERE/'../../final_lammps/all-slots'/name
        with gzip.open(published/'answers.jsonl.gz') as stream:
            before = keyed([json.loads(line) for line in stream])
        after = keyed(unpack(new/'answers.json.gz'))
        if before.keys()!=after.keys():
            raise ValueError('different replay population: '+name)
        source = unpack(new/'provenance.json.gz')
        old = json.loads((published/'provenance.json').read_bytes())['replay']
        if source['pins']!=pins or any(source[k]!=old[k] for k in ('slot','journal','manifest','source_failures')):
            raise ValueError('replay provenance mismatch: '+name)
        changed = 0
        for key,row in after.items():
            relevant = ('label','outcome','agreement','value')
            delta = {k:[before[key].get(k),row.get(k)] for k in relevant if before[key].get(k)!=row.get(k)}
            if delta:
                changed += 1
                changes.append(dict(slot=slot,key=key,delta=delta))
        metrics_same = unpack(prior/'metrics.json.gz')==unpack(new/'metrics.json.gz')
        report.append([slot,len(after),changed,metrics_same,source['manifest']])
    with (HERE/'submitline-replay.csv').open('w',newline='') as out:
        writer=csv.writer(out)
        writer.writerow(['slot','answer_rows','changed_answers','raw_route_and_lineage_metrics_identical','sealed_manifest_sha256'])
        writer.writerows(report)
    (HERE/'submitline-changes.json').write_text(json.dumps(changes,indent=2)+'\n')
    print(report)


if __name__=='__main__':
    main()
