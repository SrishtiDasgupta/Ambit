"""Project components from masked views before comparing them with actor truth."""
import gzip
import json
from pathlib import Path
import re
import tarfile
from projection import prediction
from baseline_fairness import worker_opens, last_writer, scheduler_comments
from record_tags import comment_records
from suite import tag_answer
from view_adapter import owner,host_time
from window_report import combined


def snapshots(raw):
    records={}
    for archive in raw.glob('*-node*-evidence.tar.gz'):
        with tarfile.open(archive) as t:
            for m in t:
                match=re.fullmatch(r'job-(\d+)/scontrol.txt',m.name)
                if match:
                    line=t.extractfile(m).read().decode()
                    session=re.search(r'\bAllocNode:Sid=(\S+):(\d+)\b',line)
                    if session:
                        records[match[1]]=dict(host=session[1],session=session[2],ref=f'{archive.name}#{m.name}')
    return records


def predictions(out,raw,plan,ids):
    root=Path(plan['workdir'])
    final=str(root/'results/msd.dat')
    worker=worker_opens(raw)
    views={v:json.loads(gzip.decompress((out/'views'/f'{v}.json.gz').read_bytes())) for v in ['V1','V2','V3','V4','AMBIT']}
    sched=snapshots(raw)
    def unknown(cause):return dict(unknown_cause=cause)
    def na():return dict(not_applicable='view has no worker file relation')
    def returned(value,refs):return dict(value=value,refs=refs)
    def relation(r,func):
        return returned(func(r['value']),r['refs']) if 'value' in r else r
    rows={}
    for view,d in views.items():
        def creator(job):
            return prediction(view,'case/child_creator',dict(subject=job),d,root)
        j2,j3=creator(ids['J2']),creator(ids['J3'])
        query=dict(subject=ids['J4'],read_path=final)
        if view=='AMBIT':
            producer=prediction(view,'case/producer_call',query,d,root)
            pair=prediction(view,'case/producer_consumer_pair',query,d,root)
            dep=producer if 'value' in pair else pair
            last=relation(pair,lambda v:v[0]==ids['J3'])
        elif view in ('V2','V4'):
            jobs={j['job']:j for j in d['jobs']}
            files=[dict(o,interval=None) if view=='V2' else o for o in worker if o.get('success') and o['host_path']==final]
            w=[o for o in files if o['write']]
            reads=[o for o in files if o['read'] and o['capture_job']==ids['J4']]
            writers={last_writer(w,r,jobs) for r in reads}
            gap=unknown('no unique file relation in path and time evidence' if view=='V4' else 'view lacks comparable file evidence')
            if len(writers)==1 and None not in writers:
                winner=writers.pop()
                producer=creator(winner)
                last=returned(winner==ids['J3'],[o['evidence'] for o in w+reads])
            else:producer=last=gap
            dep=producer
        else:producer=dep=last=na()
        rows[view]=[j2,producer,dep,j3,last]
    base=views['V4']
    records=[dict(j,ref=j['evidence']) for j in base['jobs']]
    def timed(j):
        info=sched.get(j,{})
        sub=dict(next(r for r in records if r['job']==j),host=info.get('host'),ref=info.get('ref'))
        r=host_time(sub,records,{k['job']:owner(base['rows'],k['job']) for k in records})
        peers=[k for k in records if k['job']!=j and sub['host'] in k['hosts'] and k['start']<=sub['submit']<=k['end']]
        return r or unknown('multiple allocations on submitting host at submission' if len(peers)>1 else 'no uniquely credited parent')
    rows['host/time']=[timed(ids['J2']),na(),na(),timed(ids['J3']),na()]
    for channel,only in [('V5-env','tag-only-env'),('V5-comment','tag-only-comment')]:
        registry=raw/channel/'issued.json'
        issued=json.loads(registry.read_bytes()) if registry.exists() else {}
        records=[json.loads(l) for l in (out/channel/'observations.jsonl').read_text().splitlines()]
        if channel=='V5-comment':
            for j,values in scheduler_comments(raw,json.loads((out/'comments.json').read_bytes())).items():
                for v in values:records.extend(comment_records(j,v))
        if issued and not set(issued)<=set(r['token'] for r in records):raise ValueError('missing direct tag evidence '+channel)
        if not issued and any(r['token'] for r in records):raise ValueError('unexpected tag on untagged arm')
        def tagged(j):
            r=tag_answer(channel,j,'allocation',records,issued)
            return returned(r['value'],[channel+'/observations']) if r else unknown('no eligible environment tag' if channel=='V5-env' else 'no eligible allocation comment')
        x,y=tagged(ids['J2']),tagged(ids['J3'])
        rows[only]=[x,na(),na(),y,na()]
        v4=rows['V4']
        rows[channel]=[combined(v4[0],x),v4[1],v4[2],combined(v4[3],y),v4[4]]
    return rows,views['AMBIT'],sched
