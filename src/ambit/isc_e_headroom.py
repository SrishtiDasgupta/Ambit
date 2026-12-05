"""Measure job-attributed peaks from verified native sources on each recorder host."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import struct

from .isc_scenario_stage_b_recheck import captures
from .isc_view_first_test import sockets
from .network_socket_operation_v03 import _TRANSPORTS_BY_ID
from .network_socket_record_decoder import socket_record_bytes
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals

BIN_NS = 100_000_000
CHANNELS = {'opens':'filesystem','execs':'success','connects':'network-connect'}
CAMPAIGNS = ('isc-s1','isc-s2','isc-s2b','isc-s3r1','isc-s3-e1','isc-s4',
             'noaa-rf913','noaa-rf914','traj-t001','ens-e912')


def job_owner(intervals: dict, pid: int, begin: int, end: int) -> int | None:
    jobs = {task[0] for lo,hi,task in intervals.get(pid,()) if lo<=begin<=end<hi}
    return next(iter(jobs)) if len(jobs)==1 else None


def bin_peaks(counts: dict[int,int]) -> dict:
    peak = max(counts.values(),default=0)
    return dict(events=sum(counts.values()), peak_events_per_second=10*peak,
                peak_bins=sorted(i for i,n in counts.items() if n==peak))


def job_index(root: Path, label: str) -> tuple[dict,dict]:
    jobs, pins = {}, {}
    def load(p):
        blob=p.read_bytes()
        pins[str(p)]=sha256(blob).hexdigest()
        return json.loads(blob)
    def add(case,role,job):
        if job is not None:
            number=int(job)
            if number in jobs:
                raise ValueError(f'duplicate job {number}')
            jobs[number]=dict(case=case,role=role)
    if label.startswith('isc-'):
        for row in load(root/'ordinary/controller-result.json')['cases']:
            case=row['case']
            if label in ('isc-s2','isc-s2b'):
                for role in ('staging','members_job'):
                    add(case,role,row[role]['job_id'])
            elif label.startswith('isc-s3'):
                for role in ('parent','child'):
                    add(case,role,row[role])
            else:
                add(case,'scientific job',row['job_id'])
    else:
        for p in sorted(root.glob('*-ordinary.json')):
            if p.name=='agent-ordinary.json':
                continue
            for row in load(p)['cases']:
                add(p.name.removesuffix('-ordinary.json'), 'fixed control',
                    row.get('job_id',row.get('facts',{}).get('job_id')))
    return jobs,pins


def transfer_counts(raw: dict, intervals: dict, counts: dict):
    width=socket_record_bytes(decode_network_sensor_record(raw['network-transfer/context.jsonl']))
    # Only the trailing Unix pathname block differs in the two admitted ABIs.
    fmt=struct.Struct(f'<HHIQQ28xI32xHH{width-92}x')
    for version,subtype,size,begin,end,pid,op,transport in fmt.iter_unpack(raw['network-transfer/events.raw']):
        if (width,version) not in ((352,3),(400,4)) or size!=width or subtype not in (1,2,3,4):
            raise ValueError('unsupported socket transfer framing')
        if op not in (5,6) or pid not in intervals:
            continue
        owner=job_owner(intervals,pid,begin,end)
        if owner is not None:
            counts[owner][f'{_TRANSPORTS_BY_ID[transport].value}_{"send" if op==5 else "receive"}']+=1


def measure_host(root: Path, host: str, jobs: dict) -> dict:
    archive,raw,pins,receipt=captures(root,host)
    binding,_,life,execs=life_sources(raw)
    if (binding['source_host'],binding['boot_id'])!=(host,receipt['audit']['binding']['boot_id']):
        raise ValueError('capture host or boot differs')
    notices=[n for n in _native_notices(raw['notices.jsonl'],host,binding['boot_id']) if n['job_id'] in jobs]
    intervals,_=_rank_process_intervals(life,execs,notices)
    ranks=defaultdict(set)
    for n in notices:
        ranks[n['job_id']].add((n['step_id'],n['global_task_id']))
    proved=defaultdict(set)
    for lifetimes in intervals.values():
        for _,_,(job,step,rank) in lifetimes:
            proved[job].add((step,rank))
    start=json.loads(raw['process/events.jsonl'].split(b'\n',1)[0])['payload']
    delta=datetime.fromisoformat(start['started_at_utc'].replace('Z','+00:00'))-datetime(1970,1,1,tzinfo=timezone.utc)
    offset=((delta.days*86400+delta.seconds)*1_000_000+delta.microseconds)*1000-start['started_boot_ns']
    bins=defaultdict(lambda:defaultdict(Counter))
    utc=defaultdict(lambda:defaultdict(Counter))
    operations=defaultdict(Counter)
    def add(job,kind,at,op):
        if job is not None:
            bins[job][kind][at//BIN_NS]+=1
            utc[job][kind][(at+offset)//BIN_NS]+=1
            operations[job][op]+=1
    for _,op in file_records(raw):
        add(job_owner(intervals,op.tgid,op.entry_boot_ns,op.exit_boot_ns),'opens',op.exit_boot_ns,
            'existing_open_close' if op.result>=0 else 'missing_open' if op.result_errno==2 else 'other_failed_open')
    for e in execs:
        add(job_owner(intervals,e.tgid,e.boot_ns,e.boot_ns),'execs',e.boot_ns,'fork_exec_wait')
    for _,c in sockets(raw,'network-connect',set(intervals)):
        if c.operation.value=='connect':
            add(job_owner(intervals,c.tgid,c.entry_boot_ns,c.exit_boot_ns),'connects',c.exit_boot_ns,
                'tcp_connect' if c.transport.value=='tcp' and c.result_errno==0 else 'other_connect')
    transfer_counts(raw,intervals,operations)
    health={n:s['status'] for n,s in receipt['replay']['native_source_audit']['sources'].items()}
    streams=json.loads(raw['capture-storage-report.json'])['archive_terminal_receipts']
    hosts={}
    for job in sorted(ranks):
        hosts[job]=dict(rank_notices=sorted(ranks[job]),joined_ranks=sorted(proved[job]),
                        peaks={k:bin_peaks(bins[job][k]) for k in CHANNELS}, operations=operations[job],
                        boot_bins={k:dict(bins[job][k]) for k in CHANNELS},
                        estimated_utc_bins={k:dict(utc[job][k]) for k in CHANNELS})
    return dict(host=host,boot=binding['boot_id'],clock_offset_ns=offset,owner_scope='SPANK rank-entry and native process descendants',
                jobs=hosts,health=health,archive=str(archive),archive_sha256=receipt['archive']['sha256'],
                delivery_terminals={role:streams.get(role,{}).get('terminal_sha256') for role in health},
                members_sha256={k:pins[k] for k in ('notices.jsonl','process/events.jsonl','success/events.jsonl',
                'filesystem/filesystem.raw','network-connect/events.raw','network-transfer/events.raw')})


def extract(work: Path):
    work.mkdir(parents=True,exist_ok=True)
    for label in CAMPAIGNS:
        root=Path('temp/ambit-worker-profiles-'+label)
        jobs,pins=job_index(root,label)
        for manifest in sorted((root/'sealed-inputs').glob('white-lion-node*.json')):
            dst=work/f'{label}-{manifest.stem}.json'
            if dst.exists():
                raise FileExistsError(dst)
            print(label,manifest.stem,flush=True)
            data=measure_host(root,manifest.stem,jobs)
            data.update(campaign=label,job_index=jobs,index_sources=pins)
            with dst.open('x') as out:
                json.dump(data,out,sort_keys=True,allow_nan=False)
                out.write('\n')


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('work',type=Path)
    extract(args.parse_args().work)
