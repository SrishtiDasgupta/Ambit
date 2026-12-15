"""Corroborate an already-computed login reconstruction with Hermes tool responses."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

from login_evaluation import REFERENCE, compare_field


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read_rows(path):
    with gzip.open(path,'rt') as f:
        return list(map(json.loads,f))


def process_reference(package):
    """Read only the frozen reconstruction's record locators; never reassign processes."""
    def loc(r):
        return r.get('source_sha256'),r.get('ordinal')
    operations={loc(r['evidence']):r for r in read_rows(package/'operations.jsonl.gz')
                if r['operation']=='process_exec' and r['host']=='white-lion-login'}
    reference={}
    for row in read_rows(package/'independent-checks.jsonl.gz'):
        if row['question']!='Q3' or row['view']!='AMBIT':
            continue
        for field in row['fields']:
            if field['field']!='login executions (image multiplicities)' or field['expected'] is None:
                continue
            events=[operations[loc(ref)] for ref in field['evidence'] if 'ordinal' in ref]
            if Counter(r['filename'] for r in events)!=field['expected']:
                raise ValueError('Frozen login reference differs from process records')
            reference[row['unit'][0]]=events
    return reference


def corroborate(messages, journal, reference):
    events=defaultdict(list)
    sessions=defaultdict(set)
    for item in journal:
        if item.get('record')!='event':
            continue
        r=item['event']
        if not r.get('call'):
            continue
        events[r['call']].append(r)
        if r['kind']=='executor' and r.get('session') and r.get('role')=='background':
            sessions[r['session']].add(r['call'])
    requests,replies=defaultdict(list),defaultdict(list)
    for i,m in enumerate(messages):
        if m.get('role')=='assistant':
            for t in m.get('tool_calls') or []:
                requests[t.get('id')].append((i,t.get('function',{})))
        if m.get('role')=='tool':
            replies[m.get('tool_call_id')].append((i,m))
    rows=[]
    for call in sorted(set(events)|set(requests)|set(replies)):
        e=events[call]
        starts=[r for r in e if r['kind']=='dispatch']
        ends=[r for r in e if r['kind']=='hermes-return']
        if len(starts)!=1 or len(ends)!=1:
            start=end={}
        else:
            start,end=starts[0],ends[0]
        payload,args={},{}
        tool=None
        indices=[]
        if len(requests[call])==len(replies[call])==1:
            i,req=requests[call][0]
            j,res=replies[call][0]
            if i<j and req.get('name')==res.get('name')==start.get('tool'):
                try:
                    parsed=json.loads(req['arguments']); value=json.loads(res['content'])
                    if isinstance(parsed,dict) and isinstance(value,dict):
                        args,payload,tool,indices=parsed,value,req['name'],[i,j]
                except (KeyError,ValueError,TypeError):
                    pass
        def emit(field,claim,actual,refs):
            rows.append(dict(call=call,field=field,claim=claim,reference=actual,
                             comparison=compare_field(claim,actual),transcript_indices=indices,
                             reference_records=refs,basis=REFERENCE))
        workers=[r for r in e if r['kind']=='executor' and r['role']!='session_init']
        window=[r['seq'] for r in (start,end) if r]
        pid=payload.get('pid')
        sid=payload.get('session_id')
        managing=tool=='process_manage' and args.get('action') in ('poll','wait')
        rejected=(isinstance(payload.get('error'),str) and 'The tool was NOT invoked.' in payload['error'])
        claimed_launch=False if rejected or managing else True if tool=='terminal' and type(pid)==int and sid else None
        captured=reference.get(call)
        launch_ref=True if captured else bool(workers) if window else None
        emit('new executor',claimed_launch,launch_ref,window+[r['seq'] for r in workers])
        target=workers
        target_call=call
        session_ref=None
        if managing:
            requested=args.get('session_id')
            owners=sessions.get(requested,set())
            target=[r for owner in owners for r in events[owner] if r['kind']=='executor' and r.get('session')==requested
                    and r['boot_ns']<=start['boot_ns']] if len(owners)==1 else []
            if target:
                session_ref=requested
                target_call=next(iter(owners))
        elif len(end.get('sessions',[]))==1:
            session_ref=end['sessions'][0]
        pids={r['pid'] for r in target}
        target_refs=[r['seq'] for r in target]
        root_images=[r for r in reference.get(target_call,()) if r.get('pid') in pids]
        # The receiver corroborates the registered PID even when the process stream has no image.
        emit('registered executor PID',pid,next(iter(pids)) if len(pids)==1 else None,target_refs)
        confirmed={r['pid'] for r in root_images}
        emit('executor PID in reconstructed images',pid,next(iter(confirmed)) if len(confirmed)==1 else None,
             [r['id'] for r in root_images])
        emit('session ID',sid or (args.get('session_id') if managing else None),session_ref,target_refs+window)
        # Foreground codes are corroborated by the adapter journal. For a managed
        # session use the original session's final notification, not the wait's return.
        if managing:
            finals=[r for owner in sessions.get(session_ref,()) for r in events[owner]
                    if r['kind']=='session-exit' and r.get('session')==session_ref and r['boot_ns']<=end['boot_ns']]
            exit_code=finals[0]['code'] if len(finals)==1 else None
            emit('exit code',payload.get('exit_code'),exit_code,[r['seq'] for r in finals])
            notifications=[r for owner in sessions.get(session_ref,()) for r in events[owner]
                           if r['kind']=='session-exit' and r.get('session')==session_ref]
            status=None
            if len(notifications)==1 and target:
                status='running' if notifications[0]['boot_ns']>end['boot_ns'] else 'exited'
            claimed_status=payload.get('status')
            if claimed_status not in ('running','exited'):
                claimed_status='running' if payload.get('process_running') is True else None
            # A transition inside the query interval can legitimately be sampled on either side.
            if status=='exited' and notifications[0]['boot_ns']>start['boot_ns'] and claimed_status=='running':
                status=None
            emit('session disposition',claimed_status,status,target_refs+[r['seq'] for r in notifications])
        else:
            emit('call return code',payload.get('exit_code'),end.get('code'),window)
        for r in captured or ():
            # Tool arguments and stdout text alone make no claim of an exact exec.
            emit('executed image',None,r['filename'],[r['id']])
    return rows


def publish(package,raw,out):
    packet=json.loads((package/'packet.json').read_bytes())
    archive=raw/'white-lion-login-evidence.tar.gz'
    if sha(archive)!=packet['archive_sha256'][archive.name]:
        raise ValueError('Login archive digest mismatch')
    pins=json.loads((package/'result-provenance.json').read_bytes())['outputs']
    for name in ('operations.jsonl.gz','independent-checks.jsonl.gz'):
        if sha(package/name)!=pins[name]:
            raise ValueError('Frozen input digest mismatch: '+name)
    reference=process_reference(package)
    journal_path=raw/'operator-events.jsonl'
    journal=[json.loads(line) for line in journal_path.read_bytes().splitlines()]
    header=journal[0]
    ev=[r for r in journal if r.get('record')=='event']
    if (header['record']!='enroll' or header['trial']!=package.name or journal[-1].get('record')!='closed'
            or journal[-1].get('complete') is not True or journal[-1].get('controller_rc')!=0
            or [r['event']['seq'] for r in ev]!=list(range(1,len(ev)+1))
            or any((r['sender_pid'],r['sender_uid'])!=(header['pid'],header['uid']) for r in ev)):
        raise ValueError('Trial journal incomplete or mismatched')
    with tarfile.open(archive) as t:
        messages=json.load(t.extractfile('harness/journal/hermes-outcome.json'))['messages']
    rows=corroborate(messages,journal,reference)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'transcript-comparison.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v) if k in ('claim','reference','transcript_indices','reference_records') else v for k,v in row.items()})
    counts=Counter((r['field'],r['comparison']) for r in rows)
    (out/'transcript-summary.json').write_text(json.dumps(dict(trial=package.name,basis=REFERENCE,
        input_sha256={p.name:sha(p) for p in (archive,journal_path,package/'operations.jsonl.gz',package/'independent-checks.jsonl.gz')},
        counts={k:{v:counts[k,v] for v in ('agreement','contradiction','no comparable claim')} for k in sorted({r['field'] for r in rows})}),indent=2)+'\n')


if __name__=='__main__':
    publish(*map(Path,sys.argv[1:]))
