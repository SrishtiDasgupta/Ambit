"""Statistical projections of an exported table. No replay or workload dependencies."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

from .attributed_operations import checked, digest, encode, publication


def measure(rows: list, assignment: dict, spec: dict) -> dict:
    coverage = assignment['coverage'].get(spec['coverage'], dict(expected=['assignment'],covered=[],
                    unavailable=['assignment'],full=False,reason='measurement unavailable for this assignment',sources=assignment['sources']))
    counted = [r for r in rows if r['stage']==spec['stage'] and r['actor'] in spec['actors']
               and (spec['operation']=='*' or r['operation']==spec['operation']) and r['outcome'] in spec['outcomes'] and r['unit']==spec['unit']
               and all(r.get(k)==v for k,v in spec.get('where',{}).items())]
    ids = [r['id'] for r in counted]
    subtotal = sum(r['value'] for r in counted)
    cells = defaultdict(Counter)
    unresolved = []
    for row in counted:
        item, context = row.get(spec['item']), row.get(spec['context'])
        if item is None or context is None:
            unresolved.append(row['id'])
            continue
        cells[str(context)][str(item)] += 1
    for context in assignment.get('contexts',{}).get(spec['coverage'],spec.get('contexts',[])):
        cells[str(context)]
    sets = {c:set(v) for c,v in cells.items()}
    union = set().union(*sets.values())
    multiplicity = Counter(k for items in sets.values() for k in items)
    full = coverage['full']
    complete_sets = full and not unresolved
    result = dict(coverage=coverage, row_ids=ids, subtotal=subtotal, total=subtotal if full else None,
                  unit=spec['unit'], unresolved_projection=unresolved, counts=cells,
                  members={c:sorted(items) for c,items in sets.items()}, union=sorted(union),
                  overlap=sorted(i for i,n in multiplicity.items() if n>1),
                  intersections={f'{a},{b}':sorted(sets[a]&sets[b]) for a,b in combinations(sorted(sets),2)},
                  exclusive={c:sorted(i for i in items if multiplicity[i]==1) for c,items in sets.items()} if complete_sets else None)
    universe=assignment.get('item_universe',{}).get(spec['coverage'])
    result['neither']=sorted(set(universe)-union) if universe is not None and complete_sets else None
    if spec['unit']=='occurrence':
        n,d,k=len(ids)-len(unresolved),len(union),sum(map(len,sets.values()))
        result.update(N=n,D=d,K=k,B=k-d,R=n-k, decomposition_complete=bool(complete_sets))
    return result


def ratio(numerator, denominator):
    return numerator/denominator if denominator else None


def profile_summary(keys, trials, values, measurement):
    rows=[values[k][measurement] for k in keys]
    n=len(keys)
    positive=[r for r in rows if r['subtotal']>0]
    unknown_presence=sum(r['total'] is None and not r['subtotal'] for r in rows)
    sums=sum(r['subtotal'] for r in rows)
    complete=all(r['total'] is not None for r in rows)
    elig=[k for k in keys if trials[k].get('eligible') is True]
    known=[k for k in keys if trials[k].get('eligible') is not None]
    chosen=sum(trials[k].get('chosen') is True for k in elig)
    return dict(assigned=n, assignments=keys, science=dict(Counter(trials[k]['science'] for k in keys)),
                states=dict(Counter(trials[k]['state'] for k in keys)), subtotal=sums,
                mean=sums/n if n and complete else None, mean_bounds=[ratio(sums,n),sums/n if n and complete else None],
                observed_positive=len(positive), unknown_presence=unknown_presence,
                presence_bounds=[ratio(len(positive),n),ratio(len(positive)+unknown_presence,n)],
                mean_when_present=mean(r['total'] for r in positive) if positive and not unknown_presence
                    and all(r['total'] is not None for r in positive) else None,
                eligible=elig, eligibility_known=len(known), eligible_fraction=ratio(len(elig),n) if len(known)==n else None,
                chosen=chosen, choice_given_eligible=ratio(chosen,len(elig)) if len(known)==n
                    and all(trials[k].get('chosen') is not None for k in elig) else None,
                incomplete=[k for k,r in zip(keys,rows) if r['total'] is None])


def difference(source, destination):
    l1,u1=source['mean_bounds']
    l2,u2=destination['mean_bounds']
    return dict(point=destination['mean']-source['mean'] if None not in (destination['mean'],source['mean']) else None,
                bounds=[l2-u1 if None not in (l2,u1) else None, u2-l1 if None not in (u2,l1) else None])


PAIRS=('AD','BC','AB','DC')
STRATUM=('campaign','workload','controller','interface','start','group','reference_contract')


def summarize(trials, values, specs):
    strata=defaultdict(lambda:defaultdict(list))
    for key,t in trials.items():
        strata[tuple(t.get(k) for k in STRATUM)][t['block']].append(key)
    out=[]
    for attrs, blocks in strata.items():
        sets=[[block] for block in blocks]
        if len(blocks)>1:
            sets.append(sorted(blocks))
        for block_list in sets:
            keys=sorted(k for block in block_list for k in blocks[block])
            for name in specs:
                profiles={p:profile_summary([k for k in keys if trials[k]['profile']==p],trials,values,name) for p in 'ABCD'}
                deltas={}
                for a,b in PAIRS:
                    # Pool only when both profiles have identical relative block weights.
                    weights=[(sum(trials[k]['profile']==a for k in blocks[block]),
                              sum(trials[k]['profile']==b for k in blocks[block])) for block in block_list]
                    comparable=all(i and j and i*weights[0][1]==j*weights[0][0] for i,j in weights)
                    delta=difference(profiles[a],profiles[b]) if comparable else dict(point=None,bounds=[None,None])
                    deltas[f'{a}-{b}']=dict(delta, comparable=comparable)
                ab,dc=(deltas[k]['point'] for k in ('A-B','D-C'))
                # A-D also has to share block weights to compare the two archive-denial contrasts.
                common_weights = deltas['A-D']['comparable']
                out.append(dict(stratum=dict(zip(STRATUM,attrs)),blocks=block_list,measurement=name,profiles=profiles,
                                deltas=deltas, interaction=dc-ab if common_weights and None not in (dc,ab) else None))
    return out


def references(contrasts):
    out=[]
    for fixed in contrasts:
        if fixed['stratum']['controller']!='fixed':
            continue
        for agent in contrasts:
            f,a=fixed['stratum'],agent['stratum']
            if a['controller']!='agent' or f['workload']!=a['workload'] or fixed['measurement']!=agent['measurement']:
                continue
            incompatible=[k for k in ('start','interface') if f[k]!=a[k]]
            if f['group']=='demonstration' or a['group']!='comparison':
                incompatible.append('study role')
            if not f.get('reference_contract') or f.get('reference_contract')!=a.get('reference_contract'):
                incompatible.append('no shared reference scope and assignment contract')
            for direction in fixed['deltas']:
                delta=agent['deltas'][direction]['point']
                control=fixed['deltas'][direction]['point']
                out.append(dict(fixed=fixed['blocks'],agent=agent['blocks'],measurement=fixed['measurement'],direction=direction,
                                reasons=incompatible, status='incompatible' if incompatible else 'unavailable'
                                if None in (delta,control) else 'comparable',
                                point=delta-control if not incompatible and None not in (delta,control) else None))
    return out


def analyze(bundle: Path, spec_path: Path, output: Path) -> None:
    raw=(bundle/'manifest.json').read_bytes()
    if (bundle/'manifest.sha256').read_text().strip()!=digest(raw):
        raise ValueError('manifest digest mismatch')
    manifest=checked(json.loads(raw),'ambit.attributed-operations/v1')
    data=(bundle/'operations.jsonl').read_bytes()
    if digest(data)!=manifest['operations_sha256']:
        raise ValueError('operations digest mismatch')
    spec_bytes=spec_path.read_bytes()
    if digest(spec_bytes) != manifest['measurement_sha256']:
        raise ValueError('measurement specification differs from the export; export with the intended specification')
    specs=checked(json.loads(spec_bytes),'ambit.operation-measurements/v1')['measures']
    trials=manifest['trials']
    rows=defaultdict(list)
    seen=set()
    for line in data.splitlines():
        row=json.loads(line)
        if row['trial'] not in trials or row['id'] in seen or digest(encode([row['trial'],row['identity']]))!=row['id']:
            raise ValueError('invalid occurrence identity')
        seen.add(row['id'])
        rows[row['trial']].append(row)
    if len(seen)!=manifest['rows']:
        raise ValueError('row inventory disagrees')
    values={k:{n:measure(rows[k],t,s) for n,s in specs.items()} for k,t in trials.items()}
    contrasts=summarize(trials,values,specs)
    result=dict(schema='ambit.operation-analysis/v1',manifest_sha256=digest(raw),spec_sha256=digest(spec_bytes),
                analyzer_sha256=digest(Path(__file__).read_bytes()),
                trials=values,contrasts=contrasts,controller_comparisons=references(contrasts))
    with publication(output) as tmp:
        (tmp/'analysis.json').write_bytes(encode(result))
        lines=['Trial | Profile | Science | Accepted jobs | Observed jobs','--- | --- | --- | ---: | ---:']
        for k,t in trials.items():
            jobs=values[k].get('jobs',{})
            lines.append(f"{k} | {t['profile']} | {t['science']} | {jobs.get('total') if jobs.get('total') is not None else 'unknown'} | {jobs.get('subtotal','—')}")
        (tmp/'summary.md').write_text('\n'.join(lines)+'\n')
