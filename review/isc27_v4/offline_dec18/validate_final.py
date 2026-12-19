"""Reconcile per-unit exports, independent package inventories, and the final ledger."""
import csv
import json
from collections import Counter
from gr4j_extension import OUT, REPLAY, LEDGER, LABEL, read, table
from populations import GR,BASE
from pathlib import Path
import hashlib

def csv_rows(file):
    with (OUT/file).open() as f:return list(csv.DictReader(f))

def main():
    slots={r['slot'] for r in LEDGER}
    compare=csv_rows('verdict-comparison.csv')
    assert len(slots)==len(LEDGER)==len(compare) and {r['slot'] for r in compare}==slots
    diff=csv_rows('verdict-differences.csv')
    assert sum(int(r['different'])+int(r['unpaired']) for r in compare)==len(diff)
    outcomes=csv_rows('replay-outcomes.csv')
    assert sum(int(r['units']) for r in outcomes)==sum(r['question_rows'] for r in LEDGER)
    assert all(r['cause'] and r['cause']!='unverified' for r in diff)
    witness=csv_rows('witness-units.csv')
    assert len({(r['slot'],r['unit'],r['component'],r['view']) for r in witness})==len(witness)
    assert all((r['slot']=='102')==(r['basis']==LABEL) for r in witness)
    src=OUT/'sweep/units.jsonl'
    sweep=[json.loads(line) for line in src.read_text().splitlines()]
    groups=Counter((r['repetition'],r['unit']) for r in sweep)
    assert set(groups.values())=={5}
    totals=csv_rows('sweep-totals.csv')
    assert len(totals)==5
    for r in totals:
        counts=Counter(x['verdict'] for x in sweep if x['setting']==r['setting'])
        assert all(counts[k]==int(v) for k,v in r.items() if k!='setting')
        assert sum(counts.values())==len(groups)
    new=[json.loads(s) for s in (OUT/'sweep/newly-wrong.jsonl').read_text().splitlines()]
    assert new==[r for r in sweep if r['new_wrong']]
    owners={r['unit']:json.loads(r['expected']) for r in witness if r['slot']=='102' and r['component']=='job submitting call'}
    detailed=[]
    for r in new:
        if r['pattern']=='submitted job set':
            chosen=r['unit'].split('/')[0]
            for j in set(r['chosen'])-set(r['truth']):
                detailed.append(dict(slot=r['repetition']+100,setting=r['setting'],unit=r['unit'],job=j,chosen_call=chosen,true_call=owners[j]))
        else:
            detailed.append(dict(slot=r['repetition']+100,setting=r['setting'],unit=r['unit'],job=r['unit'].split('/')[0],chosen_call=r['chosen'],true_call=r['truth']))
    table('newly-wrong-calls.csv',detailed)
    prev=csv_rows('prevalence.csv')
    assert {r['slot'] for r in prev}=={r['slot'] for r in LEDGER if r['population'] in ('GR4J','LAMMPS')}
    for r in prev:
        folder=(GR if r['workload']=='GR4J' else BASE)/r['slot']
        assert len(read(folder/'packet.json')['jobs_submitted'])==int(r['jobs'])
        # Every already identified cross-host artifact read must be represented.
        pairs={a['read'] for rows in read(folder/'metrics.json')['views']['AMBIT']['declared_artifacts'].values() for a in rows if a.get('read') and a.get('write') and a['read'].split('/')[0]!=a['write'].split('/')[0]}
        assert int(r['cross_node_read_opens'])>=len(pairs),(r['slot'],pairs)
    mech=csv_rows('mechanisms.csv')
    records=[json.loads(s) for s in (OUT/'mechanism-units.jsonl').read_text().splitlines()]
    for r in mech:
        units=[x for x in records if x['view']==r['view'] and x['mechanism']==r['mechanism']]
        assert len(units)==len({(x['slot'],x['unit']) for x in units})
        assert all(sum(x['verdict']==k for x in units)==int(r[k]) for k in ('correct','wrong','unknown'))
    events=csv_rows('cost.csv')
    assert len(events)==len(slots) and all(not r['missing_counters'] for r in events)
    pin=hashlib.sha256((REPLAY/'ledger.json').read_bytes()).hexdigest()
    print('validated',pin,len(slots),'captures,',len(prev),'natural trials,',len(sweep),'sweep rows,',len(witness),'witness rows')

if __name__=='__main__':main()
