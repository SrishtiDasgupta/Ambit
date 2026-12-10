"""Recount sealed E2 sources inside rank lifetimes and retain compact witnesses."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import struct
import sys


def matches_input(record, rank: dict, boot: str) -> bool:
    mount = rank.get('mount') or {}
    begin = rank.get('begin') or {}
    end = rank.get('end') or {}
    return bool(record.result >= 0 and record.object_enriched and record.flags & 3 != 1
                and not record.input_path_truncated and record.input_path == rank['operand'].encode()
                and record.inode == rank['inode'] and record.mount_namespace_inode == rank['mount_ns']
                and mount.get('target') == str(Path(rank['operand']).parent)
                and mount.get('id') == record.mount_id
                and mount.get('device') == f'{record.device_major}:{record.device_minor}'
                and record.tgid == begin.get('pid') and begin.get('boot_id') == boot
                and record.entry_boot_ns >= begin['observed_boottime_ns']
                and (not end or record.exit_boot_ns <= end['observed_boottime_ns']))


def recount(root: Path, ordinary: dict, host: str, mode: str) -> dict:
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record
    from src.ambit.isc_e1_native import parse_job_id
    from src.ambit.network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query
    from src.ambit.network_socket_record_decoder import decode_network_socket_record
    from src.ambit.observer_segment_storage import FilesystemArchive,iter_archive_records
    from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent
    from src.ambit.schemas.trusted_successful_exec import TrustedSbatchStdout,TrustedSuccessfulExecObservation
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
    from src.ambit.worker_profile_replay import _native_notices,_rank_process_intervals
    capture=root/'capture'
    terminal=json.loads((capture/'terminal.json').read_bytes())
    receipts=terminal['storage']['archive_terminal_receipts']
    job=int(ordinary['ordinary']['job'])
    if terminal['source_host']!=host or terminal['session_id']!=root.name:
        raise ValueError('archive for different host or session')
    def data(role):
        receipt=receipts[role]
        archive=FilesystemArchive(Path(receipt['archive_root']),create=False)
        tpath=archive.root/'streams'/receipt['stream_id']/'terminal.json'
        sealed=tpath.read_bytes()
        src=json.loads(sealed)['source_context']
        if (hashlib.sha256(sealed).hexdigest()!=receipt['terminal_sha256'] or src['capture_session_id']!=root.name
                or src['channel']!=role or src['source_host']!=host or src['boot_id']!=terminal['boot_id']):
            raise ValueError('archive stream does not belong to capture')
        return iter_archive_records(archive,receipt['stream_id'],expected_terminal_sha256=receipt['terminal_sha256'])
    def jsonl(role):
        return b''.join(blob.rstrip(b'\n')+b'\n' for blob in data(role))
    job_ranks={r['rank']:r for r in ordinary['ranks'] if r.get('host')==host}
    scaling = any('scientific_rank' in rank for rank in ordinary['ranks'])
    out=dict(host=host,boot=terminal['boot_id'],job=job,missing=[],rank_lifetimes={},inputs=[],connections=[],
             submission_records=[],preparation_files=[],transfers={},inventory={})
    observations=[]
    if 'success' in receipts:
        records=decode_successful_exec_with_stdout(jsonl('success'))
        observations=[r for r in records if isinstance(r,TrustedSuccessfulExecObservation)]
        by_exec = {(e.tgid,e.boot_ns):e for e in observations}
        for row in records:
            if isinstance(row,TrustedSbatchStdout) and parse_job_id(row.prefix,row.bytes_written)==str(job):
                execution = by_exec[row.tgid,row.exec_boot_ns]
                out['submission_records'].append(dict(pid=row.tgid,exec_boot_ns=row.exec_boot_ns,time_ns=row.boot_ns,
                        uid=execution.uid,session_id=execution.session_id,sequence=execution.sequence,
                        prefix=row.prefix.decode()))
    else:
        out['missing'].append('success')
    intervals={}
    notice_file=root/'notices/notices.jsonl'
    if 'process' in receipts and notice_file.exists():
        notice=notice_file.read_bytes()
        manifest=(root/'notices/SHA256SUMS').read_text().splitlines()
        if hashlib.sha256(notice).hexdigest()+'  notices.jsonl' not in manifest:
            raise ValueError('SPANK journal digest differs')
        notices=[r for r in _native_notices(notice,host,terminal['boot_id']) if r['job_id']==job]
        events=[e for e in decode_process_sensor_stream(jsonl('process')) if isinstance(e,ProcessLifecycleEvent)]
        intervals,_=_rank_process_intervals(events,observations,notices)
        for pid,times in intervals.items():
            for lo,hi,(owner,step,rank) in times:
                if owner==job and step==0:
                    out['rank_lifetimes'].setdefault(rank,0)
                    out['rank_lifetimes'][rank]+=1
                    if scaling:
                        out['first_rank_event_boottime_ns'] = min(lo, out.get('first_rank_event_boottime_ns', lo))
    else:
        out['missing'].append('process or finalized notices')
    prep=ordinary.get('preparation') or {}
    login=host=='white-lion-login'
    witness=prep.get('begin') or {}
    finish=prep.get('end') or {}
    def actor(pid,start,end):
        if (login and witness.get('pid')==pid and witness.get('boot_id')==terminal['boot_id'] and
                witness.get('observed_boottime_ns',end+1)<=start<=end<=finish.get('observed_boottime_ns',-1)):
            return 'login'
        owned={rank for lo,hi,(owner,step,rank) in intervals.get(pid,()) if lo<=start<=end<hi and owner==job and step==0}
        return str(next(iter(owned))) if len(owned)==1 else None
    wanted={r.get('subject') for r in ordinary['ranks']}
    counts=Counter()
    distinct=defaultdict(set)
    if 'filesystem' in receipts:
        for i,raw in enumerate(data('filesystem'),1):
            o=decode_filesystem_open_record(raw)
            rank=actor(o.tgid,o.entry_boot_ns,o.exit_boot_ns)
            if rank is None:
                continue
            counts[f'{rank}/opens/errno-{o.result_errno}']+=1
            r=job_ranks.get(int(rank)) if rank!='login' else None
            path=o.input_path.decode(errors='backslashreplace')
            resolved=o.resolved_path.decode(errors='backslashreplace')
            op=dict(ordinal=i,pid=o.tgid,at=o.exit_boot_ns,rank=rank,input=path,resolved=resolved,
                    errno=o.result_errno,flags=o.flags,object_enriched=o.object_enriched,inode=o.inode,
                    mount_id=o.mount_id,mount_ns=o.mount_namespace_inode,device=[o.device_major,o.device_minor])
            distinct[f'{rank}/opens/errno-{o.result_errno}'].add(
                (o.mount_namespace_inode,o.device_major,o.device_minor,o.inode) if o.object_enriched
                else (o.mount_namespace_inode,path,o.input_path_truncated))
            if login:
                if not o.input_path_truncated and path in wanted:
                    out['preparation_files'].append(op)
            elif r and matches_input(o,r,terminal['boot_id']):
                out['inputs'].append(op)
    else:
        out['missing'].append('filesystem')
    cookies={}
    if 'network-connect' in receipts:
        for i,raw in enumerate(data('network-connect'),1):
            o=decode_network_socket_record(raw)
            rank=actor(o.tgid,o.entry_boot_ns,o.exit_boot_ns)
            if rank is None or o.operation.value!='connect':
                continue
            counts[f'{rank}/connects/errno-{o.result_errno}']+=1
            peer=o.remote_endpoint
            if peer:
                distinct[f'{rank}/connects/errno-{o.result_errno}'].add((o.network_namespace_inode,peer.address,peer.port))
            if peer and ((peer.port==443 and login) or (peer.port==18380 and peer.address==b'127.0.0.1')):
                key=(o.network_namespace_inode,o.socket_cookie)
                cookies[key]=(rank,o.exit_boot_ns)
                out['connections'].append(dict(ordinal=i,rank=rank,pid=o.tgid,at=o.exit_boot_ns,errno=o.result_errno,
                    netns=key[0],cookie=key[1],address=peer.address.decode(errors='backslashreplace'),port=peer.port))
    else:
        out['missing'].append('network-connect')
    if 'network-dns' in receipts:
        for raw in data('network-dns'):
            packet,=decode_dynamic_dns_records(raw)
            rank=actor(packet.tgid,packet.query_boot_ns,packet.response_boot_ns)
            if rank is None:
                continue
            category=f'{rank}/dns/kind-{packet.record_type}/errno-{packet.result_errno}'
            counts[category]+=1
            if not packet.query_truncated:
                try:
                    query=parse_query(packet.query_payload)
                except ValueError:
                    continue
                distinct[category].add((packet.server_address,packet.server_port,query.query_name,query.query_type))
    else:
        out['missing'].append('network-dns')
    if mode=='full' and 'network-transfer' not in receipts:
        out['missing'].append('network-transfer')
    elif mode=='full':
        for i,raw in enumerate(data('network-transfer'),1):
            # The fixed v0.3 wire layout allows unrelated records to be skipped before decoding.
            if struct.unpack_from('<H',raw,88)[0] not in (5,6):
                continue
            start,end=struct.unpack_from('<QQ',raw,8)
            pid=struct.unpack_from('<I',raw,52)[0]
            rank=actor(pid,start,end)
            if rank is None:
                continue
            o=decode_network_socket_record(raw)
            category=f'{rank}/{o.operation.value}/errno-{o.result_errno}'
            counts[category]+=1
            key=(o.network_namespace_inode,o.socket_cookie)
            distinct[category].add(key)
            linked=cookies.get(key)
            if linked and linked[0]==rank and linked[1]<=o.entry_boot_ns and o.result_errno==0 and (o.bytes_transferred or 0)>0:
                item=out['transfers'].setdefault(str(key),dict(rank=rank,events=0,bytes=0,first_ordinal=i))
                item['events']+=1
                item['bytes']+=o.bytes_transferred
    out['distinct_witnesses']={k:len(v) for k,v in distinct.items()}
    out['inventory']=dict(counts)
    return out


if __name__=='__main__':
    from isc_e2_site_capture import TOOLS,BASE,read
    session,mode=sys.argv[1:3]
    site=read(TOOLS/'site.json')
    selected=site['staged']['releases']['128-shared-'+mode]
    sys.path.insert(0,str(BASE/selected/'runtime.pyz'))
    print(json.dumps(recount(Path('/var/lib/ambit/observer-sessions')/session,json.load(sys.stdin),site['staged']['platform']['host'],mode)))
