import gzip
import json
import subprocess
from pathlib import Path
from src.ambit.isc_campaign_v4_normalize import normalize, scheduler_inventory
from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS

root = Path('/nfshome/ambit-round1-sealed') / sys.argv[1]
manifest = json.loads((root/'manifest.json').read_bytes())
jobs, _ = scheduler_inventory(root, manifest)
dirs = {}
records = []
for j in jobs:
    raw = subprocess.check_output(['sacct','-X','-nP','-j',j['job'],'-o',
                                   'JobIDRaw,Submit,WorkDir,SubmitLine'],text=True)
    job, submit, cwd, line = raw.rstrip('\n').split('|',3)
    if (job,submit,line) != (j['job'],j['submit'],j['submitline']):
        raise ValueError('Historical accounting mismatch for '+job)
    dirs[job] = cwd
    records.append(raw.strip())
data = normalize(root,manifest,operator_journal=Path('/var/lib/ambit-call-boundaries')/root.name/'events.jsonl',
                 checker_root=Path('/var/lib/ambit-option-b'), submission_directories=dirs)
scored = score([u for u in data['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)
result = dict(clock=data['q2_synchronised_clock_v4'],rows=scored['rows'],bindings=data['bindings'],owners=data['job_calls'],accounting=records,
              source_failures=data['source_failures'])
print(base64.b64encode(gzip.compress(json.dumps(result).encode())).decode())
