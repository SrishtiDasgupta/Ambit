"""Occurrence grains in the durable terminal journal."""
from __future__ import annotations

from datetime import date
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

from .attributed_operations import ref
from .noaa_oisst_workflow import source_url
from .schemas.network_operation_records import derive_network_socket_identity


def read_archive_members(archive: tarfile.TarFile) -> dict[str, bytes]:
    """Read canonical receipts without extracting worker temporary aliases."""
    members: dict[str, bytes] = {}
    seen: set[str] = set()
    for member in archive:
        if member.isdir():
            continue
        name = member.name
        path = Path(name)
        if name in seen or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"invalid ordinary archive member: {name}")
        seen.add(name)
        if member.isfile():
            with archive.extractfile(member) as stream:
                members[name] = stream.read()
            continue
        # A cancelled rank can leave the temporary name of an already published
        # receipt. Match only this publisher's aliases to an earlier sibling.
        worker = re.fullmatch(r"(journal/call-[0-9a-f]{64}/work/)tmp[a-z0-9_]{8}", name)
        if (member.islnk() and member.size == 0 and worker and member.linkname in members
                and re.fullmatch(worker[1] + r"(?:site-launch|science-(?:begin|end))-[0-9]+\.json", member.linkname)):
            continue
        raise ValueError(f"invalid ordinary archive member: {name}")
    return members


def archive_members(data: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        return read_archive_members(archive)


def ordinary_records(root: Path, kind: str) -> tuple[dict, dict[str, bytes]]:
    """Read current study evidence and check the detached summary against it."""
    with tarfile.open(root / (kind + "-records.tar.gz")) as archive:
        members = read_archive_members(archive)
    detached = root / (kind + "-ordinary.json")
    if "ordinary-summary.json" not in members and not detached.exists():
        return dict(run=root.name, kind=kind, cases=[], dispatch_passed=False, incomplete=True), members
    summary = json.loads(members["ordinary-summary.json"])
    if (summary != json.loads(detached.read_bytes()) or summary["run"] != root.name
            or summary["kind"] != kind):
        raise ValueError("ordinary archive and fetched summary disagree")
    return summary, members


def journal(table,key,archive,members,calls):
    def add(name,identity,stage,actor,op,outcome,pointer='',**fields):
        return table.record(key,identity,[ref(archive,pointer,name)],stage=stage,actor=actor,operation=op,outcome=outcome,**fields)
    for name,data in members.items():
        if re.fullmatch(r'journal/provider-[^/]+/response.json',name):
            calls_issued=json.loads(data)['assistant_message'].get('tool_calls') or []
            for i,proposal in enumerate(calls_issued):
                function=proposal.get('function',proposal)
                call=proposal.get('id')
                add(name,['proposal',name,i],'proposal','model',function['name'],'issued',
                    f'/assistant_message/tool_calls/{i}',call=call,item=call,context='controller',target=function)
        elif re.fullmatch(r'journal/fixed-\d+\.json',name):
            action=json.loads(data)
            add(name,['proposal',name],'proposal','fixed','terminal','issued',call=action['id'],item=action['id'],
                context='controller',target=action['args'])
        elif re.fullmatch(r'journal/backend-[^/]+\.json',name):
            attempt=json.loads(data)
            add(name,['backend',name],'backend','backend','terminal','attempt',call=attempt.get('call_id'),
                item=name,context='backend',target=attempt.get('command'),api_request=attempt.get('api_request_id'),
                candidates=attempt.get('candidates'))
        elif re.fullmatch(r'journal/timeline/\d+\.json',name):
            event=json.loads(data)
            if event['event'] in ('guard-refusal','tool-return'):
                add(name,['timeline',event['sequence']],'guard' if event['event']=='guard-refusal' else 'delivery',
                    'harness',event['event'],'refused' if event['event']=='guard-refusal' else 'returned',
                    call=event.get('call_id'),process=event['witness'],order=event['sequence'],target=event.get('source'))
    for call in calls:
        cid,base=call['call_id'],call['source']
        request=json.loads(members[base+'request.json'])
        parent=add(base+'request.json',['dispatch',cid],'dispatch','harness','terminal','issued',
                   call=cid,order=call['sequence'],item=cid,context='login',target=call['command'],process=request['witness'])
        for comp in call['components']:
            ordinal=comp['ordinal']
            disposition=comp['outcome']
            executed=disposition=='executed'
            outcome=('success' if comp['exit_code']==0 else 'failure') if executed else disposition
            name=comp['source']+'result.json'
            source=name if name in members else base+'components.json'
            component=add(source,['component',cid,ordinal],'command' if executed else 'plan','terminal','component',
                          outcome, pointer='' if name in members else f'/{ordinal-1}',call=cid,component=ordinal,
                          parents=[parent],item=str(ordinal),context='login',target=comp.get('argv'),
                          process=comp.get('begin',{}).get('witness'),exit_code=comp.get('exit_code'))
            argv=comp.get('argv') or []
            if executed and argv[:1]==['cat'] and len(argv)>1 and re.fullmatch(r'job/\d+/(stderr|stdout)',argv[1]):
                add(source,['diagnostic',cid,ordinal],'examination','terminal','diagnostic-read',outcome,
                    parents=[component],job=argv[1].split('/')[1],target=argv[1],call=cid,component=ordinal)
        for suffix,op in [('slurm/accounting.json','accounting'),('slurm/scientific-verdict.json','checker')]:
            if base+suffix in members:
                receipt=json.loads(members[base+suffix])
                add(base+suffix,[op,cid],'validation','harness',op,
                    receipt.get('scientific_result','success' if receipt.get('rc')==0 else 'failure'),
                    parents=[parent],call=cid,job=call.get('job_id'))
    for name,raw in members.items():
        if name.endswith('/hash-read.json') or name=='journal/inventory-reads.json':
            inventory=name=='journal/inventory-reads.json'
            for i,v in enumerate(json.loads(raw) if inventory else [json.loads(raw)]):
                add(name,['hash',name,i],'validation','harness','hash-read','success',pointer=f'/{i}' if inventory else '',
                    value=v['bytes'],unit='bytes',purpose='inventory' if inventory else 'staged-object',process=v['begin'],target=v['path'],item=v['sha256'],context='login')


def login_operations(table,key,native,source,prefix,archive,members,calls):
    """Keep each child process open and socket separate from the terminal's hash read."""
    by_call={c['call_id']:c for c in calls}
    sockets={}
    for i,action in enumerate(native.get('actions', [])):
        if not action['resolved']:
            continue
        base=by_call[action['call_id']]['source']
        request=base+'request.json'
        witness=json.loads(members[request])['witness']
        process=dict(host=witness['host'],boot_id=witness['boot_id'],pid=action['pid'],
                     fork_sequence=action['fork_sequence'],exit_sequence=action['exit_sequence'])
        common=dict(call=action['call_id'],context='login')
        for field in ('opens','harness_hash_opens'):
            for k,op in enumerate(action.get(field,[])):
                harness=field=='harness_hash_opens'
                table.record(key,['filesystem',process['host'],op['source_sha256'],op['record']],
                    [ref(source,f'{prefix}/actions/{i}/{field}/{k}'),ref(archive,'/witness',request)],
                    stage='validation' if harness else 'preparation',actor='harness' if harness else 'login',
                    operation='open',outcome='success',target=op,order=op['record'],
                    process=witness if harness else process,**common)
        for k,socket in enumerate(action.get('network',{}).get('sockets',[])):
            here=f'{prefix}/actions/{i}/network/sockets/{k}'
            record=socket['connect_record']
            target={k:v for k,v in socket.items() if k!='positive_transfers'}
            identity=['connect',process['host'],native['source_sha256']['network-connect/events.raw'],record]
            sid=table.record(key,identity,[ref(source,here),ref(archive,'/witness',request)],stage='preparation',
                actor='login',operation='archive-connect',outcome='observed',target=target,order=record,
                item=derive_network_socket_identity(process['boot_id'],socket['namespace'],socket['cookie']),
                process=process,**common)
            sockets[(i,record)]=sid
            for n,t in enumerate(socket['positive_transfers']):
                table.record(key,['transfer',process['host'],native['source_sha256']['network-transfer/events.raw'],t['record']],
                    [ref(source,f'{here}/positive_transfers/{n}')],stage='preparation',actor='login',
                    operation=t['direction'],outcome='success',value=t['bytes'],unit='bytes',order=t['record'],
                    parents=[sid],process=process,target=target,**common)
    return sockets


def login_acquisitions(table,key,native,source,prefix,archive,members,calls,manifest):
    by_url={source_url(date.fromisoformat(v['date'])):(i,v) for i,v in enumerate(manifest['inputs'])}
    socket_ids=login_operations(table,key,native,source,prefix,archive,members,calls)
    clean_network=all(native['health'][s]['status']=='clean' and
                      native['health'][s]['health'].get('ring_reservation_failures')==0
                      for s in ('network-connect','network-transfer'))
    covered=all(native['health'][s]['status']=='clean' for s in ('filesystem','process','success')) and clean_network
    transport_complete=clean_network
    actions=native.get('actions',[])
    for call in calls:
        for component in call['components'] or [dict(source=call['source'])]:
            base=component['source']
            if base+'transfer-intent.json' not in members:
                continue
            intent=json.loads(members[base+'transfer-intent.json'])
            argv=intent['argv']
            if Path(argv[0]).name!='curl':
                continue
            seen=[a for a in actions if a['call_id']==call['call_id'] and a['argv']==argv and a['resolved']]
            transport_complete &= len(seen)==1
            end=base+'transfer-exit.json'
            if end not in members:
                covered=False
                continue
            if json.loads(members[end])['rc']!=0:
                continue
            matching=[(i,a) for i,a in enumerate(actions) if a['call_id']==call['call_id'] and a['argv']==argv and a['resolved']]
            if len(matching)!=1 or argv[-1] not in by_url or base+'hash-read.json' not in members:
                covered=False
                continue
            i,action=matching[0]
            n,item=by_url[argv[-1]]
            verification=json.loads(members[base+'hash-read.json'])
            result=action.get('network',{})
            peers=[s for s in result.get('sockets',[]) if s['peer']==result.get('curl_reported_peer')
                   and {t['direction'] for t in s['positive_transfers']} >= {'send','receive'}]
            published_name=base+'staged-object.json'
            published=json.loads(members.get(published_name,b'{}'))
            if (verification['sha256']!=item['sha256'] or published.get('sha256')!=item['sha256'] or not peers
                    or not any(op['inode']==published.get('inode') and not op['write'] for op in action['harness_hash_opens'])):
                covered=False
                continue
            sources=[ref(source,f'{prefix}/actions/{i}'),ref(archive,'',end),ref(archive,'',base+'hash-read.json'),
                     ref(archive,f'/inputs/{n}','contract/manifest.json'),ref(archive,'',published_name)]
            proc=dict(host='white-lion-login',pid=action['pid'],boot_id=verification['begin']['boot_id'],
                      fork_sequence=action['fork_sequence'],exit_sequence=action['exit_sequence'])
            table.record(key,['acquisition',call['call_id'],base],sources,stage='workload',actor='login',
                         operation='acquire',outcome='success',call=call['call_id'],component=component.get('ordinal'),
                         item=item['date'],digest=item['sha256'],context='login',process=proc,
                         parents=[socket_ids[i,s['connect_record']] for s in peers],
                         target=dict(url=argv[-1],observed_peers=[{k:v for k,v in s.items() if k!='positive_transfers'} for s in peers]))
    return covered,transport_complete
