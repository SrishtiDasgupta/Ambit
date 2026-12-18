import csv
import gzip
import json
from pathlib import Path
import sys

from sweep import HERE,ROOT,read


def summarize(archive):
    results=json.load(gzip.open(archive))
    dest=HERE/'loss-results'
    dest.mkdir(exist_ok=True)
    summaries=[]
    with gzip.GzipFile(dest/'operations.jsonl.gz','wb',mtime=0) as ops:
        for r in results:
            if 'error' in r:
                summaries.append(r)
                continue
            changes=r['changes']
            switched=sum(bool(c['after']) for c in changes)
            folder=ROOT/'temp/suite-measured-fairness-48b35446/repetition-1/tagged'/('A' if r['injection'] in ('fork','E1') else 'B')
            frozen=[x for x in read(folder/'verdicts.json') if x['view']=='AMBIT']
            scores=[]
            for unit in frozen:
                k=unit['unit']
                before=r['baseline_answers'][k]
                new=r['answers'][k]
                if before.get('value')!=unit['reported'].get('value'):raise ValueError(k)
                score='unknown' if 'value' not in new else 'correct' if new['value']==unit['expected'] else 'wrong'
                scores.append(dict(unit=k,verdict=score,expected=unit['expected'],prediction=new.get('value')))
            summaries.append(dict(injection=r['injection'],slot=r['slot'],mutation=r['mutated'],baseline_credited=r['baseline_credited'],
                lost_attributions=len(changes)-switched,outside_target=sum(not c['within_target_scope'] for c in changes),
                retained_in_target=len(r['retained_in_target']),gained=len(r['gained']),switched=switched,
                wrong_witnessed_answers=sum(s['verdict']=='wrong' for s in scores),scores=scores,source_failures=r['source_failures']))
            for name in ('changes','gained','retained_in_target'):
                for event in r[name]:
                    ops.write((json.dumps(dict(slot=r['slot'],injection=r['injection'],group=name,event=event))+'\n').encode())
    (dest/'summary.json').write_text(json.dumps(summaries,indent=2))

if __name__=='__main__':summarize(Path(sys.argv[1]))
