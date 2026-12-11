"""Report closure without exporting private file lists."""
import hashlib
import json
from pathlib import Path

root = Path('/nfshome/ambit-account-postarchive-20261211')
hosts = ['white-lion-' + name for name in ('login', 'node1', 'node2', 'node3', 'node4')]
result = {'hosts': {}, 'catalogs': {}, 'complete': True}
for host in hosts:
    summary = root / (host + '.errors')
    inventory = root / (host + '.jsonl.gz')
    hashes = root / (host + '.hash-review.json')
    names = root / (host + '.review.json')
    entry = {'closed': inventory.exists(), 'hash_review_closed': False}
    for path, kind in ((summary, 'scan'), (hashes, 'hashes'), (names, 'names')):
        try:
            data = json.loads(path.read_bytes())
        except (FileNotFoundError, ValueError):
            continue
        if kind == 'scan':
            for key in ('rows', 'errors', 'volatile_proc_errors'):
                entry[key] = data.get(key)
        elif kind == 'hashes':
            entry['hash_review_closed'] = True
            entry['hash_candidates'] = data['examined']
            entry['hash_errors'] = data['errors']
            entry['readable_private_hash_matches'] = len(data['matches'])
            entry['matching_digests'] = sorted({item['sha256'] for item in data['matches']})
        else:
            entry['name_matches'] = data['locations']
    positives = root / (host + '.hash-current.json')
    if positives.exists():
        checked = json.loads(positives.read_bytes())
        entry['currently_readable_hash_matches'] = len(checked)
        entry['current_examples'] = [dict(path=row['path'], identity=row['identity']) for row in checked[:8]]
    if inventory.exists():
        entry['inventory_sha256'] = hashlib.sha256(inventory.read_bytes()).hexdigest()
    result['hosts'][host] = entry
    result['complete'] &= bool(entry['closed'] and entry['hash_review_closed'] and 'name_matches' in entry)
for repo in ('software.eessi.io', 'cvmfs-config.cern.ch'):
    catalog = root / 'catalogs' / repo
    closure = catalog / 'closure.json'
    if closure.exists():
        row = json.loads(closure.read_bytes())
        row['manifest_sha256'] = hashlib.sha256((catalog / 'manifest.jsonl').read_bytes()).hexdigest()
    else:
        row = {'catalogs_received': sum(1 for _ in catalog.glob('*.C'))}
        result['complete'] = False
    result['catalogs'][repo] = row
print(json.dumps(result, sort_keys=True))
