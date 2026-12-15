"""Compare the original closure answers and artifact edges to the final uniform replay."""
import gzip
import json
from build_review import HERE, WORK, read, write_csv


def comparison():
    summary=[]
    changes=[]
    for n in range(1,12):
        slot=f'h-v4-lammps-{100+n}'
        folder=HERE/slot
        original=WORK/'review/isc27_v4/stage_campaign/final_freeze/results'/slot
        if n==7:
            summary.append((n,None,None,None,None,'failed closure; no original or final answers'))
            continue
        def answers(rows):
            return {(r['question'],json.dumps(r['unit']),r['view']):{k:r.get(k) for k in ('label','outcome','agreement','value')} for r in rows}
        def artifacts(metric):
            return {(view,artifact,edge['read']):{k:edge.get(k) for k in ('producer','consumer','write','producer_job_witness','consumer_job_witness','producer_call_witness','consumer_call_witness')}
                    for view,record in metric['views'].items() for artifact,edges in record.get('declared_artifacts',{}).items() for edge in edges if edge['read']}
        before=answers(read(original/'reader.json')['questions']['rows'])
        with gzip.open(folder/'answers.jsonl.gz','rt') as f:
            after=answers(map(json.loads,f))
        old_edges=artifacts(read(original/'metrics.json'))
        new_edges=artifacts(read(folder/'metrics.json'))
        totals=[]
        for kind,a,b in [('answer',before,after),('lineage',old_edges,new_edges)]:
            keys=[key for key in sorted(a.keys()|b.keys()) if a.get(key)!=b.get(key)]
            changes.extend((n,kind,json.dumps(key),json.dumps(a.get(key)),json.dumps(b.get(key))) for key in keys)
            totals.append(len(keys))
        summary.append((n,len(before),len(after),*totals,'compared to the original closure export'))
    write_csv(HERE/'replay-deltas.csv',['slot','original_rows','final_rows','changed_answers','changed_read_edges','basis'],summary)
    write_csv(HERE/'replay-changes.csv',['slot','kind','unit','old','new'],changes)


if __name__=='__main__':
    comparison()
