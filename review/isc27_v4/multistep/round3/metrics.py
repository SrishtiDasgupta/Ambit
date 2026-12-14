"""Declared artifact edges and independently adjudicated route components."""
from pathlib import PurePosixPath


def object_match(a, b):
    h, k = a.get('nfs_identity'), b.get('nfs_identity')
    if h and k:
        return h == k
    if not a.get('host') or not a.get('boot') or (a['host'],a['boot']) != (b['host'],b['boot']):
        return False
    x, y = a.get('object_id'), b.get('object_id')
    return bool(x and y and len(x)==len(y)==5 and all(type(n) is int for n in (*x,*y))
                and x[-1]>0 and x[-3:]==y[-3:])


def before(a,b,clocks):
    if (a['host'],a['boot'])==(b['host'],b['boot']):
        return a['returned_at']<b['at']
    x,y=clocks.get((a['host'],a['boot'])),clocks.get((b['host'],b['boot']))
    return bool(x and y and a['returned_at']+x['max_offset_ns']<b['at']+y['min_offset_ns'])


def artifact_edges(path, operations, view, owners, offsets):
    """Report each read-open, including same-job uses. An open cannot witness byte transfer."""
    clocks={(r['host'],r['boot']):r for r in offsets}
    opens=[r for r in operations if r['operation']=='open' and r.get('success') and r.get('regular') is True]
    def named(r):
        return r.get('host_path')==path or (view=='AMBIT' and r.get('resolved_host_path')==path)
    def endpoint(r):
        if view=='AMBIT':
            return [r.get('job'),r.get('call')] if r.get('job') and r.get('tree') else None
        job=r.get('capture_job')
        return [job,owners.get(job)] if job else None
    writes=[r for r in opens if r.get('write')]
    declared=[r for r in opens if named(r)]
    result=[]
    for reader in opens:
        if not reader.get('read') or not (named(reader) or (view=='AMBIT' and any(object_match(r,reader) for r in declared))):
            continue
        if not reader.get('capture_job'):
            continue
        competing=[w for w in writes if w['id']!=reader['id'] and
                   (object_match(w,reader) if view=='AMBIT' else named(w)) and not before(reader,w,clocks)]
        latest=[w for w in competing if w.get('mutation') and before(w,reader,clocks)
                and all(o['id']==w['id'] or before(o,w,clocks) for o in competing)]
        producer=endpoint(latest[0]) if len(latest)==1 else None
        result.append(dict(artifact=PurePosixPath(path).name,producer=producer,consumer=endpoint(reader),
                           read=reader['id'],write=latest[0]['id'] if len(latest)==1 else None))
    represented={r['write'] for r in result}
    for w in writes:
        if named(w) and w.get('mutation') and w['id'] not in represented:
            result.append(dict(artifact=PurePosixPath(path).name,producer=endpoint(w),consumer=None,
                               read=None,write=w['id']))
    return result or [dict(artifact=PurePosixPath(path).name,producer=None,consumer=None,read=None,write=None)]


ROUTES=('dependency','polling and resubmission','in-job resubmission','srun steps','job array','single job')


def route_rows(claims,witnesses):
    """Score each route and its owners separately from detection of the job count."""
    def key(r):
        return r['route'],tuple(r['jobs'])
    result=[]
    for route,jobs in sorted(set(map(key,claims))|set(map(key,witnesses))):
        if route not in ROUTES:
            raise ValueError(route)
        answers=[r for r in claims if key(r)==(route,jobs)]
        truth=[r for r in witnesses if key(r)==(route,jobs)]
        a=answers[0] if len(answers)==1 else {}
        w=truth[0] if len(truth)==1 else {}
        verdict='unknown'
        if a.get('calls') and all(a['calls']):
            if not w.get('calls') or not all(w['calls']) or not set(w['refs'])-set(a['refs']):
                verdict='unverified'
            else:
                verdict='correct' if a['calls']==w['calls'] else 'wrong'
        parts=[]
        for i,j in enumerate(jobs):
            left=(a.get('calls') or [None]*len(jobs))[i]
            right=(w.get('calls') or [None]*len(jobs))[i]
            v=('unknown' if not left else 'unverified' if not right or not set(w['refs'])-set(a['refs']) else
               'correct' if left==right else 'wrong')
            parts.append(dict(job=j,reported_call=left,witnessed_call=right,verdict=v))
        result.append(dict(route=route,jobs=list(jobs),prediction=a,witness=w,verdict=verdict,components=parts))
    return result
