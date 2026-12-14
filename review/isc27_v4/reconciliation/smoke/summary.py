"""Summarize only the two excluded smoke slots using their retained report rows."""
import csv
from collections import Counter
import gzip
import json
from pathlib import Path
from record import read
here=Path(__file__).resolve().parent
def edge_ref(r,k,index):
    point=r.get(k)
    if not point:return None
    if isinstance(point,dict):return point
    return index.get(point,{'id':point})
def summarize(dst):
    packet=read(dst/'packet.json'); metrics=read(dst/'metrics.json')
    with gzip.open(dst/'operations.jsonl.gz','rt') as stream:
        index={o['id']:o for o in map(json.loads,stream)}
    with (dst/'review-counts.csv').open() as stream: components=list(csv.DictReader(stream))
    data=dict(trial=dst.name,classification='test',eligible_for_counts=False,jobs=packet['jobs_submitted'],
              science=metrics['science'],accounting=metrics['accounting'],closure=packet['closure'],
              components=components,views=metrics['views'],sidecars=read(dst/'test-ledger.json')['captures'])
    summaries={}
    for view in ('AMBIT','V4'):
        summaries[view]={}
        for artifact,edges in metrics['views'][view]['declared_artifacts'].items():
            rows=[]
            for e in edges:
                sides=[edge_ref(e,k,index) for k in ('write','read')]
                rows.append(dict(producer=e.get('producer'),consumer=e.get('consumer'),
                    hosts=[x.get('host') if x else None for x in sides],
                    handle=[x.get('nfs_identity') if x else None for x in sides],
                    refs=[x.get('id') if x else None for x in sides],
                    cross_node=bool(all(sides) and sides[0].get('host') and sides[1].get('host') and sides[0]['host']!=sides[1]['host'])))
            summaries[view][artifact]=rows
    data['cross_node_evidence']=summaries
    return data
if __name__=='__main__':
    rows=[summarize(p) for p in sorted((here/'results').glob('h-v4-*-84'))]
    assert len(rows)==2
    (here/'smoke-results.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
