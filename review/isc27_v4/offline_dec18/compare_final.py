"""One-to-one comparison of the native Q rows, without treating suite truth as native Qs."""
import csv
import gzip
import json
from collections import Counter, defaultdict
from gr4j_extension import OUT, LEDGER, BASE, GR, ROOT, table
from sweep import cohorts, read

def key(row):
    return row['question'],json.dumps(row['unit'],sort_keys=True),row['view']

def main():
    before_paths={read(d/'reader.json')['slot']:d/'reader.json' for _,_,d in cohorts()}
    after=defaultdict(dict)
    for row in map(json.loads,gzip.open(OUT/'original-verdicts.jsonl.gz')):
        group=after[row['slot']]
        k=key(row)
        assert k not in group
        group[k]=row
    differences=[]
    totals=[]
    paper=Counter()
    for record in LEDGER:
        p,slot=record['population'],record['slot']
        if p in ('LAMMPS','GR4J'):
            path=(GR if p=='GR4J' else BASE)/slot/'answers.jsonl.gz'
            prior=list(map(json.loads,gzip.open(path)))
        else:
            if slot in before_paths:path=before_paths[slot]
            else:
                prefix='window-h-' if p=='window_h' else 'composite-'
                path=ROOT/'temp'/(prefix+slot.split('f23e2e')[-1])/'reader.json'
            package=read(path)
            assert package['slot']==slot
            prior=package['questions']['rows']
        a={key(r):r for r in prior}
        b=after[slot]
        assert len(a)==len(prior) and len(b)==record['question_rows'] and all(r['sha256']==record['sha256'] for r in b.values())
        counts=Counter()
        for r in b.values():
            paper[p,r['question'],r['view'],r['outcome']]+=1
        for k in sorted(a.keys()|b.keys()):
            left,right=a.get(k),b.get(k)
            old,new=[(r['label'],r['outcome'],r['agreement']) if r else None for r in (left,right)]
            if old==new:
                counts['identical']+=1
                continue
            cause='unit absent in published rows' if not left else 'unit absent in final replay' if not right else 'unverified'
            if p=='LAMMPS' and k[0]=='Q3':
                cause=right['reason']
            elif left and right and old[:2]==new[:2]:
                cause='AMBIT gained a resolved answer, enabling comparison to this unchanged view'
            elif k[0]=='Q2' and not left:
                cause='Cross-call file unit appears with credited producer and consumer in replay; '+str(right.get('reason') or 'AMBIT file lineage resolved')
            elif p.startswith('suite-') and k[0] in ('Q7','Q3'):
                cause='Published native reader: '+str(left['reason'])+'; final native reader credited submission(s)'+(
                    ' for job '+str(left['unit'][0]) if k[0]=='Q7' else ', restoring the call job set')
            counts['different' if left and right else 'unpaired']+=1
            differences.append(dict(population=p,slot=slot,question=k[0],unit=k[1],view=k[2],before=json.dumps(old),after=json.dumps(new),cause=cause))
        totals.append(dict(population=p,slot=slot,prior_source=str(path.relative_to(ROOT)),identical=counts['identical'],different=counts['different'],unpaired=counts['unpaired']))
    table('verdict-comparison.csv',totals)
    table('replay-outcomes.csv',[dict(population=p,question=q,view=v,outcome=o,units=n) for (p,q,v,o),n in sorted(paper.items())])
    with (OUT/'verdict-differences.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=['population','slot','question','unit','view','before','after','cause'])
        w.writeheader();w.writerows(differences)
    print(Counter((r['population'],r['question'],r['view'],r['before'],r['after']) for r in differences).most_common(24))
    print({k:sum(r[k] for r in totals) for k in ['identical','different','unpaired']})

if __name__=='__main__':main()
