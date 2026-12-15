"""Post-capture adjudication of foreground pending srun acknowledgements."""
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import re
import shlex
import tarfile

from src.ambit.isc_campaign_call_witness import argument_digest

DIRECT = 'direct srun from login'


def acknowledged_owners(raw, messages, jobs, files, source):
    journal=[json.loads(line) for line in (raw/'operator-events.jsonl').read_bytes().splitlines()]
    if not journal[-1].get('complete') or journal[-1].get('controller_rc')!=0:
        return {}
    header=journal[0]
    if header['record']!='enroll' or header['host']!='white-lion-login':
        return {}
    events=defaultdict(list)
    for record in journal:
        if record['record']=='event':
            if (record['sender_pid'],record['sender_uid'])!=(header['pid'],header['uid']):
                return {}
            events[record['event'].get('call')].append(record['event'])
    terms=defaultdict(list)
    for i,m in enumerate(messages):
        for req in m.get('tool_calls') or ():
            if req['function']['name']=='terminal':
                terms[req['id']].append((i,req['function']['arguments']))
    images=[]
    with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as arc:
        for record in map(json.loads,arc.extractfile('replay/success/events.jsonl')):
            p=record.get('payload',{})
            if (p.get('filename') and base64.b64decode(p['filename']['data'])==b'/usr/bin/srun'
                    and p.get('uid')==header['uid']):
                images.append(p)
    reply_counts=Counter(m.get('tool_call_id') for m in messages if m.get('role')=='tool')
    candidates=defaultdict(list)
    for i,m in enumerate(messages):
        if m.get('role')!='tool' or m.get('name')!='terminal':
            continue
        call=m.get('tool_call_id')
        if reply_counts[call]!=1 or len(terms[call])!=1 or terms[call][0][0]>=i:continue
        try:
            args=json.loads(terms[call][0][1]); output=json.loads(m['content']).get('output','')
        except (ValueError,TypeError,AttributeError):continue
        if not isinstance(output,str):continue
        ids=re.findall(r'^srun: job ([0-9]+) queued and waiting for resources$',output,re.M)
        if len(ids)!=1:continue
        job=ids[0]
        revoked=re.findall(r'^srun: Job allocation ([0-9]+) has been revoked$',output,re.M)
        if revoked and revoked!=[job]:continue
        if job not in jobs or jobs[job].get('slurm_start') not in ('None','Unknown',None):continue
        command=args.get('command','')
        if not re.fullmatch(r'[ /a-zA-Z0-9_.=:+-]+',command):continue
        argv=shlex.split(command)
        if not argv or argv[0] not in ('srun','/usr/bin/srun') or any('--jobid'.startswith(a.split('=')[0]) for a in argv[1:] if a.startswith('--')):continue
        line=[r.split('|')[-1] for r in files.get('scheduler/'+job+'.psv','').splitlines() if r.split('|')[0]==job]
        if len(line)!=1 or shlex.split(line[0])!=argv:continue
        groups=[[e for e in events[call] if e['kind']==kind] for kind in ('dispatch','executor','hermes-return')]
        if any(len(g)!=1 for g in groups):continue
        dispatch,executor,end=(g[0] for g in groups)
        if dispatch.get('background') or executor['role']!='foreground' or dispatch['args_sha256']!=argument_digest(args):continue
        peers=[p for p in images if p['session_id']==executor['pid'] and dispatch['boot_ns']<=p['boot_ns']<=end['boot_ns']]
        if len(peers)!=1:continue
        p=peers[0]
        if p.get('filename_truncated') or p.get('argv_status')!='complete':continue
        if base64.b64decode(p['argv']['data']).split(b'\0')!=[s.encode() for s in argv]+[b'']:continue
        matches=[e for e in source.get('launch_execs',{}).get(call,[]) if (e['host'],e['boot'],e['pid'],e['filename'])==(header['host'],header['boot'],p['tgid'],'/usr/bin/srun')]
        if len(matches)!=1:continue
        identity=(header['host'],header['boot'],p['tgid'],'/usr/bin/srun')
        peers_with_call={owner for owner,entries in source.get('launch_execs',{}).items() for e in entries
                         if (e['host'],e['boot'],e['pid'],e['filename'])==identity}
        if peers_with_call!={call}:continue
        # The controller records submission to whole seconds. Require its second
        # to intersect the authenticated launcher lifetime on the login clock.
        when=int(datetime.fromisoformat(jobs[job]['submit']).replace(tzinfo=timezone.utc).timestamp())*10**9
        if when+10**9<=p['realtime_min_ns'] or when>p['realtime_max_ns']+end['boot_ns']-p['boot_ns']:continue
        refs=[matches[0]['evidence'],{'file':'replay/success/events.jsonl','sequence':p['sequence'],'session':executor['pid']},
              {'file':'operator/events.jsonl','sequences':[e['seq'] for e in (dispatch,executor,end)]},
              {'file':'journal/hermes-outcome.json','message_index':i,'acknowledged_job':job},
              {'file':'scheduler/'+job+'.psv','fields':['SubmitLine','Submit','Start','State']}]
        candidates[job].append((call,refs))
    return {j:r[0] for j,r in candidates.items() if len(r)==1}


def classify_routes(metrics,source,files,answers):
    # A worker srun inside another allocation is a different route, even when
    # its executable and arguments match a login command.
    launch_sites=defaultdict(set)
    direct_step_refs=defaultdict(list)
    for receipt in source.get('receipts',[]):
        if (receipt.get('status')!='received' or receipt.get('kind')!='step'
                or receipt.get('launcher')!='srun'):continue
        key=f"{receipt['job']}.{receipt['step']}"
        creator=receipt.get('scheduler_step')
        if creator!=[receipt['host'],receipt['pid']]:
            launch_sites[key].add(None)
            continue
        launch_sites[key].add(tuple(creator))
        direct_step_refs[key].append(f"operator/launcher-evidence.json#receipt={receipt['index']}/step_snapshot:SrunHost:Pid")
    direct={step:direct_step_refs[step] for step,sites in launch_sites.items()
            if len(sites)==1 and None not in sites and next(iter(sites))[0]=='white-lion-login'}
    pending=source.get('acknowledged_pending_srun',{})
    credits=defaultdict(set)
    for r in answers:
        if r['question']=='Q3' and isinstance(r['value'],dict):
            for j in r['value'].get('submissions',[]):credits[r['view'],str(j['job'])].add(r['unit'][0])
    for view,data in metrics['views'].items():
        for r in data['routes']:
            if r['route']=='srun steps' and r['jobs'][1] in direct:
                r['route']=DIRECT
                for field in ('witness','prediction'):
                    if r[field]:
                        r[field]['route']=DIRECT
                        r[field]['refs']=r[field]['refs']+direct[r['jobs'][1]]
        for j,(call,evidence) in pending.items():
            refs=[str(e) for e in evidence]
            # Scheduler-only accounting lacks the submit host here. The terminal
            # acknowledgement is available to transcript views V1 and V4. AMBIT
            # also records that foreground launcher. V2 and V3 lack this join.
            known=view in ('V1','V4','AMBIT')
            candidates=credits[view,j]
            actual=next(iter(candidates)) if known and len(candidates)==1 else None
            verdict='unknown' if actual is None else 'correct' if actual==call else 'wrong'
            data['routes'].append(dict(route=DIRECT,jobs=[j],prediction=dict(route=DIRECT,jobs=[j],calls=[actual],refs=[refs[-2],refs[-1]]) if known else {},
                witness=dict(route=DIRECT,jobs=[j],calls=[call],refs=refs),verdict=verdict,
                components=[dict(job=j,reported_call=actual,witnessed_call=call,verdict=verdict)]))
        missing=set(data['routes_without_positive_evidence'])|{DIRECT,'srun steps'}
        data['routes_without_positive_evidence']=sorted(missing-{r['route'] for r in data['routes'] if r['prediction']})
