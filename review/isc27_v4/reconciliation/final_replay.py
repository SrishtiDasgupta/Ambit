"""Verify the frozen package against the paired replay's before hash on sealed input."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
from src.ambit.isc_campaign_job_identity import scoped_receipts

def digest(raw):return hashlib.sha256(raw).hexdigest()
def hash_obj(obj):return digest(json.dumps(obj,sort_keys=True,separators=(',',':'),default=str).encode())

def run(slot,pin):
    root=Path('/nfshome/ambit-round1-sealed')/slot
    before=json.loads((Path('/var/lib/ambit-reconciliation-1214')/(slot+'.json')).read_bytes())
    raw=(root/'manifest.json').read_bytes()
    assert digest(raw)==before['manifest']
    manifest=json.loads(raw)
    args=dict(operator_journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl',checker_root=Path('/var/lib/ambit-option-b'))
    if slot.endswith(('-81','-82')):
        args['checker_root']=Path('/var/lib/ambit-multistep-releases')/json.loads((root/'project.json').read_bytes())['workload_sha256']
        args['submission_directories']={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1] for j in manifest['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()}
    data=normalize(root,manifest,**args)
    answers=score([u for u in data['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)
    after=dict(rows=len(answers['rows']),answers=hash_obj(answers),units=hash_obj(data['question_units']),owners=hash_obj(data['job_calls']),operations=hash_obj(data['operations']),failures=data['source_failures'])
    receipts=json.loads((root/'operator/launcher-evidence.json').read_bytes())['receipts']
    reader={m:digest(Path(sys.modules['src.ambit.'+m].__file__).read_bytes()) for m in ['isc_campaign_job_identity','isc_campaign_v4_normalize','isc_campaign_v4_analysis','isc_launcher_guard']}
    result=dict(before,reader=reader,revision=pin,after=after,equal=before['before']==after,graph=data['job_graph'],receipt_statuses=Counter(r['status'] for r in scoped_receipts(receipts,data['jobs'])))
    return result
if __name__=='__main__':
    dest=Path(sys.argv[2])
    dest.write_text(json.dumps(run(sys.argv[1],sys.argv[3]),indent=2))
