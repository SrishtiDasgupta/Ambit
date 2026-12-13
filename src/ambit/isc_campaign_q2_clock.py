"""Generous synchronized-clock V4 projection of observed producer/consumer opens."""
from collections import defaultdict

from .isc_campaign_file_lineage import data_path
from .isc_campaign_q3_submissions import returned_submissions


def synchronized_projection(calls: dict, operations: list[dict], jobs: set[str]) -> dict:
    """Use returned job IDs and unique in-window client execs for job ownership."""
    submitting = defaultdict(list)
    for row in operations:
        if row["operation"] == "exec" and row["job"] is None and row.get("filename") == "/usr/bin/sbatch":
            for call in row["executor_calls"]:
                if call in calls and in_call(row, calls, call):
                    submitting[call].append(row)
    owners = {job: call for job, call in returned_submissions(calls).items()
              if job in jobs and len(submitting[call]) == 1}
    return scan_pairs(calls, operations, owners)


def scan_pairs(calls: dict, ops: list[dict], owners: dict) -> dict:
    offsets = defaultdict(list)
    for r in ops:
        if r['operation']=='exec' and r.get('realtime_min_ns') and r.get('realtime_max_ns'):
            offsets[r['host'],r['boot']].append((r['realtime_min_ns']-r['at'],r['realtime_max_ns']-r['at']))
    envelopes = {key: (min(v[0] for v in samples), max(v[1] for v in samples))
                 for key, samples in offsets.items()}

    def bounds(r, time):
        envelope = envelopes.get((r["host"], r["boot"]))
        if envelope and type(time) is int:
            return [time + envelope[0], time + envelope[1]]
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
            if not writer['job'] and not (type(calls[call].get('returned_ns')) is int and calls[call]['returned_ns'] <= calls[reader]['dispatch_ns']):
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
            regular = writer.get('regular') is True and read.get('regular') is True
            item=dict(unit=key,producer_job=writer['job'],writer=writer['evidence'],consumer=read['evidence'],
                      writer_range_ns=w,consumer_range_ns=r,writer_flags=writer['flags'],reader_flags=read['flags'],
                      ordered=ordered,subsequent_mutations=newer,unordered_competitors=uncertain,
                      latest_observed_producer=regular and ordered and not newer and not uncertain,
                      regular_file_evidence=regular,ordered_path_match=ordered and not newer and not uncertain,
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


def in_call(row: dict, calls: dict, call: str) -> bool:
    c=calls[call]
    return (call in row['executor_calls'] and (row.get('host'), row.get('boot')) == (c.get('host'), c.get('boot'))
            and type(c.get('dispatch_ns')) is int and type(c.get('returned_ns')) is int
            and c['dispatch_ns']<=row['at']<=c['returned_ns'])
