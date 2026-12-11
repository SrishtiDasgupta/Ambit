"""Seal the strict reader after verifying its evidence and predecessor."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[3]
previous = json.loads((here.parent/'option_b/final_check/reader-freeze.json').read_bytes())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

sources = {name:digest(repo/name) for name in previous['sources']}
for name, original in previous['sources'].items():
    if name != 'src/ambit/isc_campaign_v4_normalize.py':
        assert sources[name] == original, name
guard = 'src/ambit/isc_campaign_submission_guard.py'
sources[guard] = digest(repo/guard)
results = json.loads((here/'qualification.json').read_bytes())
assert [r['child'] for r in results] == ['16712','16742','16746']
for row in results:
    assert not row['capture_gaps'] and row['links'][row['parent']] == row['links'][row['child']] == ['injob']
    child, = [b for b in row['bindings'] if b['job'] == row['child']]
    assert child['binding']['verdict'] == 'unique' and child['batch_origin']['verified']
    assert child['outside_launches'] == []
    assert row['chain'][-1]['cgroup'] == child['submitter_leaf']
s3c, main = [json.loads(line) for line in (here/'regression.log').read_text().splitlines()]
assert len(s3c) == 10 and all(v == ['unknown'] for v in s3c.values())
assert main['main'] == {'correct':130,'wrong':0,'unknown':30}
assert json.loads((here/'natural.json').read_bytes())['adapter_match']
identity = hashlib.sha256(json.dumps(sources, sort_keys=True, separators=(',',':')).encode()).hexdigest()
sealed = dict(base='fd5ee4e5',sha256=identity,sources=sources,
              checks={n:digest(here/n) for n in ('qualification.json','natural.json','regression.log','tests.log')})
(here/'reader-freeze.json').write_text(json.dumps(sealed,indent=2,sort_keys=True)+'\n')
print(identity)
