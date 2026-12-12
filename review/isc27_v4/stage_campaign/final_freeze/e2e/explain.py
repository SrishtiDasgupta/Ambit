"""Read sealed catalog and argument-free environment diagnostics; export no values."""
import hashlib
import json
from pathlib import Path
import re
import sys
release, slot=sys.argv[1:]
sys.path.insert(0, release)
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_launcher_replay import generations
from src.ambit.isc_launcher_guard import generation_guard, merge_inventories, environment_verdict
root=Path('/nfshome/ambit-round1-sealed')/slot
manifest=json.loads((root/'manifest.json').read_bytes())
def sealed(name):
    data=(root/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==manifest['files'][name]['sha256']
    return data
evidence=json.loads(sealed('operator/launcher-evidence.json'))
inventory=merge_inventories(evidence['inventories'])
out={'jobs':{}, 'environments':{}, 'loader_receipts':[]}
for rr in evidence['receipts']:
    out['loader_receipts'].append({k:rr.get(k) for k in ('host','job','step','kind','status','launcher_environment')})
for scope in manifest['archives']:
    replay=read_transport(root/scope['path'],expected_host=scope['host'],expected_job=scope['job'],
                         expected_transport_sha256=scope['sha256'],directory=scope['directory'])
    for row in generations(replay):
        for job in row['prints']:
            key=str(job)
            guard=generation_guard(row,inventory)
            cat=inventory[row['host'],row['boot']]['objects']
            unknown=[]
            for op in row['opens']:
                if op['ordinal'] not in guard['unknown_ordinals']: continue
                entries=[dict(alias=k.split(':',1)[-1],**v) for k,v in cat.items() if
                         k.split(':',1)[-1]==op.get('path') or op.get('object') and op['object']==v.get('object')]
                unknown.append(dict(op,catalog=entries))
            out['jobs'][key]=dict(exec_id=row['id'],pid=row['pid'],start=row['start'],host=row['host'],boot=row['boot'],
                                  scope=scope['job'],earliest_realtime_ns=row['earliest'],guard=guard,unknown=unknown)
for job in manifest['jobs']:
    raw=sealed('operator/job-environment/'+job+'.env-vars')
    lines=raw.split(b'\n')
    seen={}
    breaks=[]
    for i,line in enumerate(lines[2:-1],3):
        key,sep,val=line.partition(b'=')
        valid=bool(re.fullmatch(rb'[A-Za-z_][A-Za-z0-9_]*',key))
        reasons=[]
        if not sep: reasons.append('no equals sign')
        if not valid: reasons.append('invalid name')
        if key in seen: reasons.append('duplicate')
        if b'\x00' in line: reasons.append('NUL')
        if reasons:
            # Print the key only if the grammar clearly bounds it as an environment name.
            name=key.decode('ascii') if sep and re.fullmatch(rb'[A-Za-z_][A-Za-z0-9_.%():-]*',key) else None
            breaks.append(dict(line=i,key=name,reasons=reasons,first_line=seen.get(key,(None,None))[0],
                same_value_as_first=(val==seen[key][1]) if key in seen else None))
        seen.setdefault(key,(i,val))
    out['environments'][job]=dict(verdict=environment_verdict(job,raw),only_NONE=lines[2:-1]==[b'NONE'],
        header_valid=lines[:2]==[f'Environment used for {job} (must be batch to display)'.encode(),b'-'*80],
        newline_terminated=lines[-1]==b'',grammar_errors=breaks,
        nonempty_loader_keys=[k.decode() for k in (b'LD_PRELOAD',b'LD_AUDIT',b'LD_LIBRARY_PATH')
                              if any(l.startswith(k+b'=') and l.partition(b'=')[2] for l in lines[2:-1])])
print(json.dumps(out,sort_keys=True))
