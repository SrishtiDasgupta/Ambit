"""Export decoded evidence for offline analysis from one sealed trial on login."""
from base64 import b64encode
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS, describe_retries, node_hours

slot = sys.argv[1]
root = Path('/nfshome/ambit-round1-sealed') / slot
manifest_bytes = (root / 'manifest.json').read_bytes()
manifest = json.loads(manifest_bytes)
data = normalize(root, manifest, operator_journal=Path('/var/lib/ambit-call-boundaries') / slot / 'events.jsonl',
                 checker_root=Path('/var/lib/ambit-option-b'))

fields = ('id host boot pid birth uid at job capture_job step rank operation success errno read path host_path '
          'application path_truncated object_id nfs_identity nfs_evidence address transport port connect_status filename argv_status '
          'attribution call unresolved_class missing_edge duplicate_of evidence').split()
ops = []
for r in data['operations']:
    op = {k:r[k] for k in fields if k in r and r[k] is not None}
    if r.get('tree'):
        op['verified_step'] = r['tree']['step']
    ops.append(op)
scores = score([u for u in data['question_units'] if u['question'] in SCORED_QUESTIONS], questions=SCORED_QUESTIONS)
result = dict(ownership_sources=ownership_sources(root) if data['jobs'] else {},slot=slot,manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
              job_calls=data['job_calls'],source_failures=data['source_failures'],operations=ops,
              questions=scores, q8=describe_retries(data['jobs'],data['operations'],data['episodes']),
              node_hours=node_hours(data['jobs'],data['job_calls']),scheduler_files={},
              missing_edges=dict(Counter(r['missing_edge'] for r in ops if r.get('unresolved_class')=='missing-edge')))
# Bound hypothetical tag observations from stored scheduler evidence without exporting environments.
# Record the analysis files actually imported by this invocation.
result['job_graph']=data.get('job_graph')
result['bindings']=data.get('bindings',[])
result['actual_reader']={name: hashlib.sha256(Path(sys.modules[name].__file__).read_bytes()).hexdigest()
    for name in ('src.ambit.isc_campaign_v4_normalize','src.ambit.isc_campaign_v4_analysis',
                 'src.ambit.isc_launcher_guard','src.ambit.isc_campaign_job_identity')
    if name in sys.modules}
result['counterfactual_v5'] = []
for j in data['jobs']:
    job=j['job']
    env=root/'operator/job-environment'/f'{job}.env-vars'
    stored=env.is_file() and any('=' in line for line in env.read_text(errors='replace').splitlines())
    p=root/'scheduler'/f'{job}.psv'
    submitted=[line.split('|')[-1] for line in p.read_text(errors='replace').splitlines()
               if line.split('|')[0]==job] if p.is_file() else []
    import shlex
    try:
        args=shlex.split(submitted[0]) if len(submitted)==1 else []
    except ValueError:
        args=[]
    launcher=Path(args[0]).name if args else None
    blocked=any(x in ('--export=NONE','--export=NIL') or (x=='--export' and i+1<len(args) and args[i+1] in ('NONE','NIL')) for i,x in enumerate(args))
    result['counterfactual_v5'].append(dict(job=job,launcher=launcher,stored_batch_environment=stored,
            export_none_or_nil=blocked,additional_verified_credit_lower=0,
            env_job_record_upper=0 if blocked or launcher in ('srun','salloc') else 1,
            direct_wrapper_upper=1 if launcher in ('sbatch','srun','salloc',None) else 0,
            measured=False))
for job in data['jobs']:
    for suffix in ('batch-script','psv'):
        name=f"scheduler/{job['job']}.{suffix}"
        if name in manifest['files']:
            result['scheduler_files'][name]=(root/name).read_text()
print(b64encode(gzip.compress(json.dumps(result,separators=(',',':')).encode(),mtime=0)).decode())
