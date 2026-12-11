"""Count successful-exec events across the retained campaign evidence archives."""
from collections import Counter
import json
import sys
from pathlib import Path
import tarfile

root = Path(__file__).resolve().parents[1]
seen = set()
counts = {}
archives = [(str(p.parent.relative_to(root)), p) for p in sorted(root.rglob('*-evidence.tar.gz'))]
if '--frozen' in sys.argv:
    data = Path('temp/isc-scope/contain')
    archives = []
    for case in json.loads((root.parent/'stage_f2/runs.json').read_bytes())['rows']:
        name = case['case']
        pins = json.loads((data/(name+'-review.json')).read_bytes())['inputs_sha256']
        archives.extend((name, Path(path)) for path in pins if '-replay-' in path and path.endswith('.tar.gz'))
    for slot in ('03-f21','04-f21','05-f21','01-f21r2','02-f21r2',*(f'{i:02}-coloc' for i in range(1,6))):
        archives.extend(('s3c-'+slot,p) for p in sorted(data.glob(f's2-s3c-{slot}-replay-*.tar.gz')))
    assert len(set(case for case,_ in archives)) == 35
for group, path in archives:
    count = counts.setdefault(group, Counter())
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            if not member.name.endswith('replay/success/events.jsonl'):
                continue
            for line in archive.extractfile(member):
                row = json.loads(line)
                payload = row['payload']
                if row['record_kind'] == 'context':
                    context = (payload['source_host'], payload['producer_instance_id'])
                elif row['record_kind'] == 'observation':
                    identity = (*context, payload['sequence'])
                    if identity not in seen:
                        seen.add(identity)
                        count[payload.get('argv_status', 'unavailable')] += 1
print(json.dumps(dict(groups=counts, total=sum(counts.values(), Counter())), indent=2))
