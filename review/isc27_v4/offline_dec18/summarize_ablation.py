"""Join masked predictions to fixed actor truth, after equality with the released intact verdicts."""
import csv
from collections import Counter
import json
from pathlib import Path
import sys
import tarfile
from sweep import HERE,cohorts,read


def summarize(archive, supplement):
    full=[]
    counts=Counter()
    with tarfile.open(archive) as source, tarfile.open(supplement) as extra:
        for rep,w,folder in cohorts():
            slot=Path(read(folder/'realization.json')['raw']).name
            name,=[n for n in source.getnames() if Path(n).name==slot+'.json']
            replays=json.load(source.extractfile(name))
            other,=[n for n in extra.getnames() if Path(n).name==slot+'.json']
            replays.update(json.load(extra.extractfile(other)))
            original={r['unit']:r for r in read(folder/'verdicts.json') if r['view']=='AMBIT'}
            for mask,answers in replays.items():
                if original.keys()!=answers.keys():raise ValueError((slot,mask,'coordinates differ'))
                for k,r in original.items():
                    answer=answers[k]
                    if 'not_applicable' in answer:v='not applicable'
                    elif 'value' not in answer:v='unknown'
                    elif answer['value']==r['expected']:v='correct'
                    else:v='wrong'
                    old=r['reported']
                    if mask=='intact' and (v!=r['verdict'] or old.get('value')!=answer.get('value') or
                                           ('value' in old)!=('value' in answer)):
                        raise ValueError((slot,k,'intact mismatch',old,answer))
                    delta=dict(repetition=rep,window=w,slot=slot,unit=k,mask=mask,baseline=r['verdict'],
                               verdict=v,baseline_answer=old.get('value'),chosen=answer.get('value'),truth=r['expected'],
                               cause=answer.get('unknown_cause'),truth_refs=r['truth_refs'])
                    full.append(delta)
                    counts[mask,r['verdict'],v]+=1
    dest=HERE/'ablation-results'
    dest.mkdir(exist_ok=True)
    for name,selected in [('units',full),('correct-to-unknown',[r for r in full if r['baseline']=='correct' and r['verdict']=='unknown']),
                          ('wrong',[r for r in full if r['verdict']=='wrong'])]:
        (dest/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in selected))
    import hashlib
    provenance=dict(input_bundle_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                    projection_bundle_sha256=hashlib.sha256(supplement.read_bytes()).hexdigest(),measured_windows=30,conditions_including_intact=10,
                    rows=len(full),intact_units=sum(r['mask']=='intact' for r in full),
                    files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
                    [HERE/'masked_reader.py',HERE/'plan.json',HERE.parent/'delegation_suite/final/submitline-pins.json']})
    (dest/'provenance.json').write_text(json.dumps(provenance,indent=2))
    with (dest/'moves.csv').open('w') as stream:
        writer=csv.writer(stream)
        writer.writerow(['mask','before','after','count'])
        writer.writerows([*k,v] for k,v in sorted(counts.items()))

if __name__=='__main__':summarize(Path(sys.argv[1]),Path(sys.argv[2]))
