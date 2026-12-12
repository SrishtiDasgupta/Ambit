"""Offline sensitivity over every trial, using the same projected names and call windows."""
import json
from collections import defaultdict
from pathlib import Path
import tarfile
from unittest.mock import patch

from src.ambit import isc_campaign_v4_normalize as normalizer

from src.ambit.isc_scope_replay_source import read_transport, pin
from src.ambit.isc_campaign_v4_normalize import read_operations
from src.ambit.isc_campaign_file_lineage import data_path

DIR = Path(__file__).resolve().parent
ROUND = DIR.parent
ROOT = next(p for p in ROUND.parents if (p / 'src/ambit').is_dir())


def source(slot):
    packet = json.loads((slot/'packet.json').read_bytes())
    folder = ROOT/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    from src.ambit.isc_campaign_shell_index import call_view, index_groups
    login_name='white-lion-login-evidence.tar.gz'
    assert pin((folder/login_name).read_bytes()) == packet['archive_sha256'][login_name]
    with tarfile.open(folder/login_name) as archive:
        groups=json.load(archive.extractfile('harness/shell-receipts.json'))
    index,_=index_groups(groups)
    calls={call:call_view(groups, item, call) for call,item in index.items()}
    ops = []
    for name, digest in packet['archive_sha256'].items():
        host = name.removesuffix('-evidence.tar.gz')
        path = folder/name
        assert pin(path.read_bytes()) == digest
        with tarfile.open(path) as tar:
            jobs = [None] if host.endswith('-login') else json.load(tar.extractfile('qualification.json'))['observed']
        for job in jobs:
            replay = read_transport(path, expected_host=host, expected_job=job,
                                    expected_transport_sha256=digest, directory='job-'+job if job else '')
            # The captured kernel uses Linux errno numbers, even on a macOS replay host.
            with patch.multiple(normalizer, EINPROGRESS=115, EALREADY=114, EISCONN=106):
                items, _, _ = read_operations(replay, calls, folder, {'files':{},'shared_filesystem_roots':['/nfshome']})
            ops.extend(items)
    return calls, ops


def clock_pairs(slot, rows):
    calls, ops = source(slot)
    # A V4 owner requires a returned job ID plus one in-window submitting exec.
    owners = {}
    for r in rows:
        if r['question'] != 'Q3' or r['view'] != 'V1' or not r['value']:
            continue
        call, = r['unit']
        submits = [o for o in ops if o['operation']=='exec' and o['job'] is None
                   and o['filename']=='/usr/bin/sbatch' and in_call(o, calls, call)]
        if len(submits)==1:
            for job in r['value']['allocations']:
                owners[job['job']] = call
    return scan_pairs(calls, ops, owners)


def scan_pairs(calls, ops, owners):
    offsets = defaultdict(list)
    for r in ops:
        if r['operation']=='exec' and r.get('realtime_min_ns') and r.get('realtime_max_ns'):
            offsets[r['host'],r['boot']].append((r['realtime_min_ns']-r['at'],r['realtime_max_ns']-r['at']))
    def bounds(r, time):
        values = offsets[r['host'],r['boot']]
        if values:
            return [time+min(v[0] for v in values),time+max(v[1] for v in values)]
    writes, readers = defaultdict(list), []
    for row in ops:
        if row['operation']!='open' or not row.get('success'):
            continue
        path = row.get('host_path')
        if not data_path(path):
            continue
        # The generous worker instrument supplies an ordinary Slurm job tag,
        # pathname, access mode and time for each job-scoped open. No task-to-
        # process or E1 chain is used. Linux flags supply the modeled mode.
        owner = owners.get(row['job'])
        if row['job'] is None:
            inside = [c for c in row['executor_calls'] if in_call(row,calls,c)]
            owner = inside[0] if len(inside)==1 else None
        if row.get('mutation') and row.get('write'):
            writes[path].append((owner,row))
        if row['job'] and owner and row.get('read'):
            readers.append((owner,path,row))
    pairs = {}
    seen_inputs=defaultdict(set)
    for reader,path,read in readers:
        job=read['job']
        seen_inputs[job].add(path)
        # Shared namespace only for known shared project mounts. A local
        # pathname is comparable within the same host and boot.
        candidates=[]
        for call,writer in writes[path]:
            same_clock=(writer['host'],writer['boot'])==(read['host'],read['boot'])
            if not (same_clock or writer.get('shared_path') and read.get('shared_path')):
                continue
            w,r = bounds(writer,writer['returned_at']),bounds(read,read['at'])
            if same_clock:
                earlier=writer['returned_at'] < read['at']
                later=read['at'] <= writer['at']
            else:
                earlier=bool(w and r and w[1]<r[0])
                start=bounds(writer,writer['at'])
                later=bool(start and r and r[1]<start[0])
            if not later:
                candidates.append((call,writer,w,r,earlier))
        for call,writer,w,r,ordered in candidates:
            if not call or call==reader or writer['job']==job:
                continue
            if writer['job'] and not (calls[call]['dispatch_ns'] < calls[reader]['dispatch_ns']):
                continue
            if not writer['job'] and not (calls[call]['returned_ns'] <= calls[reader]['dispatch_ns']):
                continue
            newer=[]
            uncertain=[]
            for _,other,ow,_,before in candidates:
                if writer['id']==other['id']:
                    continue
                if (writer['host'],writer['boot'])==(other['host'],other['boot']):
                    after = writer['returned_at'] < other['at']
                    prior = other['returned_at'] < writer['at']
                else:
                    other_start=bounds(other,other['at'])
                    our_start=bounds(writer,writer['at'])
                    after=bool(w and other_start and w[1]<other_start[0])
                    prior=bool(ow and our_start and ow[1]<our_start[0])
                if after and before: newer.append(other['id'])
                elif not prior: uncertain.append(other['id'])
            key=(call,reader,job,path)
            item=dict(unit=key,producer_job=writer['job'],writer=writer['evidence'],consumer=read['evidence'],
                      writer_range_ns=w,consumer_range_ns=r,writer_flags=writer['flags'],reader_flags=read['flags'],
                      ordered=ordered,subsequent_mutations=newer,unordered_competitors=uncertain,
                      latest_observed_producer=ordered and not newer and not uncertain,
                      byte_consumption='unknown',strict_object_lineage='unknown')
            if key not in pairs or (item['latest_observed_producer'],ordered) > (
                    pairs[key]['latest_observed_producer'],pairs[key]['ordered']):
                pairs[key]=item
    return dict(pairs=list(pairs.values()),clock_offsets=[
        dict(host=h,boot=b,anchors=len(v),min_offset_ns=min(x[0] for x in v),max_offset_ns=max(x[1] for x in v))
        for (h,b),v in sorted(offsets.items())],
        admitted_jobs=owners,worker_inputs={j:sorted(paths) for j,paths in seen_inputs.items()},
        worker_read_opens=len(readers),producer_mutations={
            location:sum(1 for rows in writes.values() for _,r in rows if (r['job'] or 'login')==location)
            for location in ['login',*owners]})


def in_call(row,calls,call):
    c=calls[call]
    return (call in row['executor_calls'] and c['dispatch_ns'] is not None
            and c['dispatch_ns']<=row['at']<=c['returned_ns'])


if __name__=='__main__':
    data={}
    for slot in sorted(ROUND.glob('h-v4-*-03')):
        rows=json.loads((slot/'reader.json').read_bytes())['questions']['rows']
        data[slot.name]=clock_pairs(slot, rows)
    (DIR/'q2-clock.json').write_text(json.dumps(data,indent=2)+'\n')
