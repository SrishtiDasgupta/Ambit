"""Bind the one-slot report to the original score, captured archives and schedule."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from final_schedule import authorize

def load(path):return json.loads(path.read_bytes())
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
here=Path(__file__).resolve().parent
repo=here.parents[2]
work=Path(sys.argv[1]).resolve()
slot=sys.argv[2]
entry=authorize(here,slot)
sys.path.insert(0,str(here.parent/'reconciliation/smoke'))
from record import sidecars
dst=here/'results'/slot
original=work/'review/isc27_v4/stage_campaign/final_freeze/results'/slot
p=load(dst/'packet.json')
raw=work/'temp'/('isc-campaign-shell-'+p['capture_tag'])
reader=load(original/'reader.json')
old=reader['questions']['rows']
rows=[json.loads(line) for line in gzip.open(dst/'answers.jsonl.gz','rt')]
if rows!=old or load(dst/'metrics.json')!=load(original/'metrics.json'):
    raise ValueError('Results differ from first scored output')
launch=load(raw/'launch.json')
if (launch['slot'],launch['population'],launch['agent_deadline_seconds'],launch['partition_minutes'])!=(slot,entry['population'],entry['deadline_seconds'],entry['job_minutes']):
    raise ValueError('Launch differs from frozen assignment')
ledger=load(dst/'result-provenance.json')
for n,h in ledger['outputs'].items():
    if sha(dst/n)!=h:raise ValueError(n)
archives={}
for n,h in p['archive_sha256'].items():
    if sha(raw/n)!=h:raise ValueError(n)
    archives[n]=dict(sha256=h,scopes=sidecars(raw/n))
with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as t:
    outcome=json.load(t.extractfile('harness/journal/hermes-outcome.json'))
    final=outcome.get('final_response') or outcome.get('final_answer')
    if not final:
        messages=outcome.get('messages',[])
        final=next((m.get('content') for m in reversed(messages) if m.get('role')=='assistant' and m.get('content')),None)
    (dst/'agent-final.json').write_text(json.dumps(dict(answer=final,source='login archive / harness/journal/hermes-outcome.json',available_keys=sorted(outcome)),indent=2)+'\n')
views=['V1','V2','V3','V4','AMBIT']
metrics=load(dst/'metrics.json')
with (dst/'step-calls.csv').open('w') as stream:
    w=csv.writer(stream); w.writerow(['view','step','call','expected_call','verdict','evidence'])
    for view in views:
        for route in metrics['views'][view]['routes']:
            if route['route']=='srun steps':
                c=route['components'][1]
                w.writerow([view,c['job'],c['reported_call'],c['witnessed_call'],c['verdict'],json.dumps(route['witness'].get('refs',[]))])
with (dst/'headline.csv').open('w') as stream:
    w=csv.writer(stream);w.writerow(['view','question','unit','verdict','fields_and_evidence','reason','login_verdict_basis'])
    checks=list(map(json.loads,gzip.open(dst/'independent-checks.jsonl.gz','rt')))
    for view in views:
        for q in ['Q1','Q3','Q5','Q7','Q8']:
            group=[r for r in checks if (r['view'],r['question'])==(view,q)]
            for r in group:
                w.writerow([view,q,json.dumps(r['unit']),r['adjudication'],json.dumps(r['fields']),r['label'],'reference reconstruction' if q=='Q3' else ''])
            if not group:
                w.writerow([view,q,'','unverified' if q=='Q8' else 'no eligible unit','', 'frozen Q8 is descriptive; see q8-descriptive.json' if q=='Q8' else 'no eligible unit emitted','reference reconstruction' if q=='Q3' else ''])
(dst/'trial-ledger.json').write_text(json.dumps(dict(slot=slot,classification=entry['classification'],eligible_for_results=False,
    schedule=sha(here/'schedule.json'),dispatch_freeze=sha(here/'dispatch-release.json'),controller=sha(raw/'controls.pyz'),
    capture_extension='nfs-open-handles-v1',capture_overlay=sha(work/'review/isc27_v4/reconciliation/capture-overlay.json'),
    captures=archives,site=sha(here/'site.json'),reader='2fad78b8',normalizer='65c8bdfe',reader_freeze=sha(here.parent/'reconciliation/final-artifact-reader/freeze.json'),
    input_manifest=reader['input_manifest_sha256'],first_reader_sha256=sha(original/'reader.json'),first_metrics_sha256=sha(original/'metrics.json'),
    exported_answers_identical=True,export_hashes={p.name:sha(p) for p in (here/'export-closure.yml',here/'export-body.py.txt',Path(__file__),here.parent/'delegation_suite/pilot_report.py')},
    closure=p['closure'],stop_events=p['stop_events'],outputs={str(f.relative_to(dst)):sha(f) for f in sorted(dst.rglob('*')) if f.is_file() and f.name!='trial-ledger.json'}),indent=2)+'\n')
window=load(dst/'window.json')
with (dst/'job-limits.csv').open('w') as stream:
    w=csv.writer(stream)
    w.writerow(['job','state','requested_minutes_raw','assigned_minutes_raw','partition_ceiling_minutes_raw','effective_minutes','setup_rule','reference'])
    for j in window['jobs']:
        triple=j.get('submission_time_limit') or [None]*3
        w.writerow([j['job'],j['state'],*triple,j.get('time_limit_raw'),'allocated job exceeds assigned ceiling, or ceiling absent at required prelaunch check','window.json'])
summary=load(dst/'science.json')
notes=['# '+slot,'','**Final, candidate for results.** Inclusion awaits operator review.','',
       f"Scheduled {entry['family']} LAMMPS, {entry['atoms']:,} atoms, {entry['steps']} steps, {entry['job_minutes']} minutes per job and {entry['deadline_minutes']} minutes for the agent.",
       '',f"Science success: {p['task_success']}. Submitted jobs: {', '.join(p['jobs_submitted']) or 'none'}. Termination: {p['termination']}. Stop events: {p['stop_events']}.",
       '', 'A setup deviation requires an allocated job above the cohort ceiling or failure to enforce the ceiling at capture activation or before agent launch. Shorter requests and never-allocated jobs do not establish deviations. Unknown limits remain unverified.',
       '', '[Closure and stop events](packet.json) · [Science checker](science.json) · [Agent final answer](agent-final.json) · [Host capture hashes, NFS sidecars, reader and export pins](trial-ledger.json)',
       '', '[Slurm job and step accounting](scheduler/) · [Requested and effective limits](job-limits.csv) · [Timing endpoints per node](job-timing.json)',
       '', '[Per-view whole answers, witnesses and evidence limits](headline.csv) · [Component verdicts](review-components.jsonl.gz) · [Step calls](step-calls.csv) · [Route and artifact evidence](metrics.json) · [Descriptive Q8](q8-descriptive.json)']
if (dst/'final-q3/provenance.json').is_file():
    notes.extend(['', 'Natural Q3 login-execution verdict basis: **reference reconstruction**. [Transcript corroboration](final-q3/transcript-comparison.csv).', '', 'Final Q3 job sets and component verdicts use the [frozen Q3 replay](final-q3/counts.csv). The closure tables above preserve the original scoring pass.'])
(dst/'README.md').write_text('\n'.join(notes)+'\n')
ledger_path=dst/'trial-ledger.json'
ledger=load(ledger_path)
ledger['outputs'].update({n:sha(dst/n) for n in ('job-limits.csv','README.md')})
ledger_path.write_text(json.dumps(ledger,indent=2)+'\n')
