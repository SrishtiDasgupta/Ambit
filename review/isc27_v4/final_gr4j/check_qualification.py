from pathlib import Path
import hashlib
import json
import sys

here = Path(__file__).resolve().parent
option = here.parent/'stage_campaign/option_b'
sys.path.insert(0,str(option))
from gr4j import forcing

out = Path(sys.argv[1])
body = json.loads((out/'job.json').read_bytes())['body']
raw = (option/'projects/gr4j/inputs/current.dly').read_bytes()
weather = forcing(raw)
assert body['sha256'] == hashlib.sha256(raw).hexdigest()
assert body['days'] == len(weather) and body['rank'] == 0
assert abs(body['precipitation_mm'] - sum(day[1] for day in weather)) < 1e-8
sample, = json.loads((out/'gates.json').read_bytes())['samples']
assert sample['gap'] is False and sample['status']=='ready'
assert str(sample['job']) == body['job']
print(json.dumps(dict(job=body['job'],science='pass',gate=sample,classification='qualification; excluded')))
