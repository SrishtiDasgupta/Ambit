"""Offline successor to the frozen suite projection. Consumes one masked view."""
from pathlib import Path
import re
import sys

FINAL = Path(__file__).resolve().parents[1]/'final'
sys.path.insert(0,str(FINAL))
from export_unit import prediction as previous_prediction


def identity(op):
    # The reader exports server, port, FSID, handle length, and handle SHA-256.
    key = op.get('nfs_identity')
    if not isinstance(key,(list,tuple)) or len(key)!=5:
        return None
    server,port,fsid,size,digest=key
    if not (server and port and fsid and isinstance(size,int) and size>0 and
            isinstance(digest,str) and re.fullmatch('[0-9a-f]{64}',digest)):
        return None
    return tuple(key)


def prediction(view,key,query,data,root):
    unit=key.split('/')[1]
    if view!='AMBIT' or unit not in ('producer_consumer_pair','producer_call'):
        return previous_prediction(view,key,query,data,root)
    subject=query['subject']
    consumer=subject[-1] if isinstance(subject,list) else subject
    path=query.get('read_path',str(root/'shared-artifact'))
    opens=[o for o in data['operations'] if o.get('operation')=='open' and o.get('success')]
    reads=[o for o in opens if o.get('job')==consumer and o.get('tree') and o.get('read')
           and o.get('host_path')==path]
    refs=[r for o in reads for r in [o['evidence'],*o.get('nfs_evidence',[])]]
    def unknown():
        return dict(unknown_cause='view lacks comparable file evidence',refs=refs or ['AMBIT.json.gz#operations'])
    keys={identity(o) for o in reads}
    if len(keys)!=1 or None in keys:
        return unknown()
    writers=[o for o in opens if o.get('write') and identity(o) in keys]
    refs.extend(r for o in writers for r in [o['evidence'],*o.get('nfs_evidence',[])])
    jobs={o.get('job') for o in writers}
    if len(jobs)!=1 or None in jobs or not all(o.get('tree') for o in writers):
        return unknown()
    producer=jobs.pop()
    times={j['job']:j for j in data['jobs']}
    end=times.get(producer,{}).get('end')
    start=times.get(consumer,{}).get('start')
    if not end or not start or end in ('Unknown','None') or start in ('Unknown','None') or end>=start:
        return unknown()
    if unit=='producer_call':
        owners={o.get('call') for o in writers}
        if len(owners)!=1 or None in owners:
            return unknown()
        value=owners.pop()
    else:
        value=[producer,consumer]
    return dict(value=value,refs=refs)
