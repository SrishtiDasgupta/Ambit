"""Rescore one sealed Round 1 slot alongside the original reader outputs."""
from collections import Counter
import hashlib
import os
from tempfile import TemporaryDirectory
import gzip
import json
from pathlib import Path
import sys

from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import credit, score, SCORED_QUESTIONS

def replay(slot, output):
    root = Path('/nfshome/ambit-round1-sealed') / slot
    manifest = json.loads((root/'manifest.json').read_bytes())
    # Stage a separate manifest beside hard links to the sealed inputs. Each
    # manifest member and native transport is verified again during normalization.
    with TemporaryDirectory(dir=root.parent) as tmp:
        overlay=Path(tmp)
        names=set(manifest['files']) | {a['path'] for a in manifest['archives']}
        for proxy in manifest.get('proxy',{}).values():
            names.update(proxy[k] for k in ('policy','access_log','witness') if k in proxy)
        for name in names:
            target=overlay/name
            target.parent.mkdir(parents=True,exist_ok=True)
            os.link(root/name,target)
        if slot.endswith("-01"):
            inventory=(Path(__file__).parent/'source'/slot/'input-objects.json').read_bytes()
            (overlay/'input-objects.json').write_bytes(inventory)
            manifest['files']['input-objects.json']={'sha256':hashlib.sha256(inventory).hexdigest()}
        if slot=='h-v4-gr4j-01':
            site=(Path(__file__).parent/'source/gr4j-pretrial-site.json').read_bytes()
            (overlay/'site.json').write_bytes(site)
            manifest['files']['site.json']={'sha256':hashlib.sha256(site).hexdigest()}
        data = normalize(overlay, manifest, operator_journal=Path('/var/lib/ambit-call-boundaries') / slot / 'events.jsonl')
    if data['source_failures'] or data['boundary_mode'] != 'operator':
        raise ValueError((slot, data['source_failures']))
    scores = score(data['question_units'], questions=SCORED_QUESTIONS)
    counts = Counter()
    witnesses = []
    for row in data['operations']:
        if row['capture_job'] is None:
            continue
        owner, status = credit(row, data['calls'], data['job_calls'])
        counts[row['capture_job'],row['operation'],bool(row.get('tree')),owner or status] += 1
        if row.get('tree'):
            witnesses.append({k:row.get(k) for k in ('id','evidence','attributed_job','call','attribution',
                                                       'host','pid','birth','operation','tree')})
    result = dict(trial=slot, questions=scores, bindings=data['bindings'], tree_operations=witnesses,
                  operations=[dict(job=job,kind=kind,placed=placed,owner=owner,count=n)
                              for (job,kind,placed,owner),n in sorted(counts.items())])
    encoded = json.dumps(result,sort_keys=True,separators=(',',':'))
    # Transport locators point back to the original sealed files after the overlay closes.
    encoded = encoded.replace('"file":"'+str(overlay)+'/', '"file":"'+str(root)+'/')
    output.write_bytes(gzip.compress(encoded.encode(),mtime=0))
    print(slot, len(scores['rows']), sorted(data['job_calls']))

if __name__ == '__main__':
    replay(sys.argv[1], Path(sys.argv[2]))
