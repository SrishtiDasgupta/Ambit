"""Read-only trial audit using the frozen release; do not export transcripts or environments."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

from src.ambit.isc_campaign_v4_normalize import normalize, scheduler_inventory
from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS, describe_retries, node_hours
from src.ambit.isc_launcher_guard import generation_guard, merge_inventories
from src.ambit.isc_launcher_replay import generations
from src.ambit.isc_scope_replay_source import read_transport

slot = sys.argv[1]
root = Path('/nfshome/ambit-round1-sealed') / slot
manifest_path = root / 'manifest.json'
manifest = json.loads(manifest_path.read_bytes())
decoded = normalize(root, manifest, operator_journal=Path('/var/lib/ambit-call-boundaries') / slot / 'events.jsonl',
                    checker_root=Path('/var/lib/ambit-option-b'))
scores = score([u for u in decoded['question_units'] if u['question'] in SCORED_QUESTIONS], questions=SCORED_QUESTIONS)
side = json.loads((root/'operator/launcher-evidence.json').read_bytes())
catalogs = merge_inventories(side['inventories'])
jobs,snapshots = scheduler_inventory(root,manifest)
launchers = []
for ar in manifest['archives']:
    replay = read_transport(root/ar['path'],expected_host=ar['host'],expected_job=ar['job'],
                            expected_transport_sha256=ar['sha256'],directory=ar.get('directory',''))
    for g in generations(replay):
        matches = {(s['command'],s['workdir']) for j in g['prints'] for s,_ in snapshots.get(j,[])
                   if (s['host'],s['alloc_sid'],s['uid'])==(g['host'],g['sid'],g['uid'])}
        if len(matches)==1:
            g['script_snapshot']=matches.pop()
        guard=generation_guard(g,catalogs,writable_guard=True)
        ordinals=set(guard['unknown_ordinals']+guard['outside_ordinals'])
        launchers.append(dict(pid=g['pid'],host=g['host'],session=g['sid'],exe=g['filename'],prints=g['prints'],
                              exec_credit=[{k:o.get(k) for k in ('call','attribution','tree','evidence','executor_calls','unplaced_edge')}
                                           for o in decoded['operations'] if o['operation']=='exec' and o['host']==g['host']
                                           and o['pid']==g['pid'] and o['at']==g['start']],
                              lifetime_complete=g['complete'],exit_sequence=g['exit_sequence'],guard=guard,
                              flagged=[o for o in g['opens'] if o['ordinal'] in ordinals]))
inventories = [dict(host=h,boot=b,uid=s['uid'],mount_namespace=s['mount_ns'],captured_boot_ns=s['captured_boot_ns'],
                    roots_count=len(s['roots']),unresolved_count=len(s['unresolved']),
                    inventory_sha256=hashlib.sha256(json.dumps(s,sort_keys=True).encode()).hexdigest())
               for (h,b),c in catalogs.items() for s in c.get('writable_inventories',[])]
missing_by_scope = Counter((o['missing_edge'],o['host'],o.get('capture_job'),o.get('step'),o['operation'])
                           for o in decoded['operations'] if o.get('unresolved_class')=='missing-edge')
output = dict(slot=slot,manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
              source_failures=decoded['source_failures'], job_calls=decoded['job_calls'], bindings=decoded['bindings'],
              job_states=[{k:j.get(k) for k in ('job','state','exit_code','hosts')} for j in jobs],
              inventory=inventories,launchers=launchers, total_operations=len(decoded['operations']),
              unresolved_classes=dict(Counter(o.get('unresolved_class','unspecified') for o in decoded['operations']
                                              if o['attribution']!='unique')),
              missing_by_scope=[dict(cause=c,host=h,job=j,step=s,operation=k,count=n) for (c,h,j,s,k),n in missing_by_scope.items()],
              missing_edges=dict(Counter(o['missing_edge'] for o in decoded['operations'] if o.get('unresolved_class')=='missing-edge')),
              questions=scores, q8=describe_retries(decoded['jobs'],decoded['operations'],decoded['episodes']),
              node_hours=node_hours(decoded['jobs'],decoded['job_calls']), proxy={h:len(r.get('rows',[])) for h,r in decoded['proxy_evidence'].items()})
print(json.dumps(output,sort_keys=True))
