"""Export minimal source locators from the immutable, operator-held trial."""
import hashlib
import json
from pathlib import Path
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_launcher_binding import scheduler_creator
from src.ambit.isc_launcher_replay import generations
from src.ambit.isc_launcher_guard import generation_guard, merge_inventories
from src.ambit.isc_campaign_v4_normalize import scheduler_inventory
from src.ambit.isc_campaign_witnesses import login_execs, submission_witnesses
from src.ambit.isc_campaign_v4_normalize import call_inventory, read_operations

def ownership_sources(root):
    manifest=json.loads((root/'manifest.json').read_bytes())
    sidefile=root/'operator/launcher-evidence.json'
    side=json.loads(sidefile.read_bytes())
    catalog=merge_inventories(side['inventories'])
    jobs,snap=scheduler_inventory(root,manifest)
    ar=next(a for a in manifest['archives'] if a['host']=='white-lion-login' and not a['job'])
    rep=read_transport(root/ar['path'],expected_host=ar['host'],expected_job=None,expected_transport_sha256=ar['sha256'],directory=ar.get('directory',''))
    receipts=[dict({k:v for k,v in c.items() if k in ('host','boot','job','step','status','launcher','kind','pid','sid','reason','uid')},index=i, scheduler_step=scheduler_creator(c, 'step', c['uid'])) for i,c in enumerate(side['receipts']) if str(c.get('job')) in {j['job'] for j in jobs}]
    gens=[]
    for g in generations(rep):
        if g['filename'] not in ('/usr/bin/srun','/usr/bin/sbatch','/usr/bin/salloc'):continue
        guard=generation_guard(g,catalog,writable_guard=True)
        gens.append(dict(pid=g['pid'],session=g['sid'],host=g['host'],boot=g['boot'],exe=g['filename'],prints=g['prints'],start=g['start'],outside_opens=[{k:v for k,v in o.items() if k in ('ordinal','path','resolved','object','requested','input_path')} for o in g['opens'] if not snap.get(next(iter(g['prints']),'')) and o['ordinal'] in guard['outside_ordinals']]))
    calls, _, _ = call_inventory(root, manifest, operator_journal=Path('/var/lib/ambit-call-boundaries') / root.name / 'events.jsonl', trial_id=root.name)
    ops, _, _ = read_operations(rep, calls, root, manifest)
    independent = login_execs(ops, calls)
    launch_execs = {c: [{k:r[k] for k in ('host','boot','pid','at','filename','evidence')} for r in rows if r['filename'] in ('/usr/bin/srun','/usr/bin/salloc','/usr/bin/sbatch')] for c,rows in independent.items()}
    direct_batch = submission_witnesses(jobs, calls, independent)
    return dict(direct_batch=direct_batch, launch_execs=launch_execs, receipts=receipts,generations=gens,receipt_source_sha256=hashlib.sha256(sidefile.read_bytes()).hexdigest(),native_archive_sha256=ar['sha256'],snapshots={j:[dict(host=s['host'],sid=s['alloc_sid'],record=ref) for s,ref in rows] for j,rows in snap.items()})
