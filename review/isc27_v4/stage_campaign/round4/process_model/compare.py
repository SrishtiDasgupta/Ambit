"""Compare the nine scoring packets and check each attributed login exec independently."""
from collections import Counter
import gzip
import json
from pathlib import Path

here = Path(__file__).resolve().parent
previous = here.parent/'reader-review'
def read(path):
    with gzip.open(path) as stream:
        return json.load(stream)
def rows(data):
    return {(r['question'], tuple(r['unit']), r['view']):r for r in data['questions']['rows']}
def projection(row):
    return {k:row.get(k) for k in ('label','value','outcome','agreement','truth')}

changes = []
totals = []
for current in sorted((here/'scores').glob('*.json.gz')):
    old = read(previous/'scores/65240bdb'/current.name)
    new = read(current)
    reference = read(previous/'background'/current.name)
    a,b = rows(old),rows(new)
    assert a.keys()==b.keys()
    diffs = Counter()
    ref_count = 0
    after = 0
    for key in a:
        q, unit, view = key
        if projection(a[key]) != projection(b[key]):
            diffs[q] += 1
            changes.append(dict(slot=new['trial'],question=q,unit=unit,view=view,
                                old=projection(a[key]),new=projection(b[key])))
        if q=='Q3' and view=='AMBIT':
            call = reference['calls'][unit[0]]
            ids = [r['ordinal'] for r in b[key]['evidence'] if 'ordinal' in r and r.get('member')=='replay/success/events.jsonl']
            ids = list(dict.fromkeys(ids))  # E1 may cite the same sbatch exec again.
            native = {r['sequence']:r['image'] for r in reference['success_records']}
            assert [native[i] for i in ids] == ((b[key]['value'] or {}).get('login_execs') or [])
            assert sorted(ids)==sorted(call['V3_overlay']['sequences']), (current.name,unit,ids)
            ref_count += len(ids)
            after += call['independent']['after']
    old_tree={r['id']:(r['call'],r['tree'].get('rank'),r['tree']['step']) for r in old['tree_operations']}
    new_tree={r['id']:(r['call'],r['tree'].get('rank'),r['tree']['step']) for r in new['tree_operations']}
    totals.append(dict(slot=new['trial'],rows=len(b),answers_changed=diffs,login_execs=ref_count,after_return=after,
                       worker_placements_added=len(new_tree.keys()-old_tree.keys()),
                       worker_placements_removed=len(old_tree.keys()-new_tree.keys()),
                       worker_owners_or_rank_changed=sum(old_tree[k]!=new_tree[k] for k in old_tree.keys()&new_tree.keys())))
assert len(totals)==9
(here/'changes.json').write_text(json.dumps(dict(trials=totals,changes=changes),indent=2)+'\n')
