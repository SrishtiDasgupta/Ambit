"""Measure label/value changes against the previously retained campaign readers."""
import gzip
import json
from pathlib import Path
here=Path(__file__).resolve().parent
campaign=here.parents[1]/'stage_campaign'


def read(path):
    raw=path.read_bytes()
    if path.suffix=='.gz':
        raw=gzip.decompress(raw)
    return json.loads(raw)


def index(path):
    return {(r['question'],json.dumps(r['unit']),r['view']):(r['label'],r['value'])
            for r in read(path)['questions']['rows']}


def compare():
    slots=sorted((here/'replays').glob('*.json.gz'))
    assert len(slots)==8
    results={}
    for new_path in slots:
        slot=new_path.name.split('.')[0]
        old_path=campaign/'round3/rescore'/new_path.name
        if slot.endswith('03'):
            old_path=campaign/'round3'/slot/'reader.json'
        old,new=index(old_path),index(new_path)
        changes=[dict(key=key,old=old.get(key),new=new.get(key)) for key in sorted(old.keys()|new.keys())
                 if old.get(key)!=new.get(key)]
        results[slot]=dict(old_rows=len(old),new_rows=len(new),changes=changes,
            q2=[dict(unit=json.loads(unit),label=val[0]) for (q,unit,v),val in new.items() if q=='Q2' and v=='AMBIT'])
    (here/'historical-comparison.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':
    compare()
