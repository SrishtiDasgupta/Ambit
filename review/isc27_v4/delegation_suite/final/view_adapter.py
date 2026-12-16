"""Project a single view's prediction exports, with no access to the scripted truth ledger."""
from collections import defaultdict

def owner(rows, job):
    found={}
    for r in rows:
        if r['question']!='Q3':continue
        value=r.get('value') or {}
        for record in value.get('submissions',[]):
            if record['job']==job and r.get('evidence'):
                found[r['unit'][0]]=r['evidence']
    if len(found)==1:
        call,refs=next(iter(found.items()))
        return dict(value=call,refs=refs)
    return None

def job_set(rows,call):
    selected=[r for r in rows if r['question']=='Q3' and r['unit']==[call]]
    if len(selected)!=1:return None
    r=selected[0];value=r.get('value') or {}
    if r['label'] not in ('resolved','declared') or value.get('completeness')=='unknown' or 'submissions' not in value or not r.get('evidence'):
        return None
    return dict(value=sorted({s['job'] for s in value['submissions']}),refs=r['evidence'])

def step_call(routes,step):
    calls=defaultdict(list)
    for route in routes:
        for component in route.get('components',[]):
            if component['job']==step and component.get('reported_call') and route.get('prediction'):
                calls[component['reported_call']].extend(route['prediction']['refs'])
    if len(calls)==1:
        call,refs=next(iter(calls.items()))
        if refs:return dict(value=call,refs=refs)
    return None

def host_time(submitter,records,job_to_call):
    """Scheduler timestamp precision is one second. Include both boundary seconds."""
    if not submitter or not submitter.get('host') or not submitter.get('submit'):return None
    matches=[r for r in records if r['job']!=submitter['job'] and submitter['host'] in r['hosts']
             and r.get('start') and r.get('end') and r['start']<=submitter['submit']<=r['end']]
    if len(matches)==1:
        ans=job_to_call.get(matches[0]['job'])
        if ans:return dict(value=ans['value'],refs=[submitter['ref'],matches[0]['ref'],*ans['refs']])
    return None

def combine_with_v4(v4, tag):
    """Combine already-exported predictions, outside either tag export process."""
    if tag is not None and 'not_applicable' in tag:
        # A comment has no step-level field. The combined view still gets V4.
        if v4 is None:
            raise ValueError('missing V4 export for combined tag view')
        return v4
    if v4 is None:return tag
    if tag is None:return v4
    if tag['value']!=v4['value']:return None
    return dict(value=tag['value'],refs=v4['refs']+tag['refs'])

def abstain(reason,refs):
    if not reason or not refs:
        raise ValueError('an unknown prediction requires the view diagnostic and its evidence')
    return {'unknown_cause':reason,'refs':list(refs)}

def allocation_prediction(view,rows,job,diag):
    result=owner(rows,job)
    if result:return result
    # diag belongs to this view's masked export. Never consult expected-causes.
    if diag['view']!=view or str(diag['job'])!=job or not diag['refs']:
        raise ValueError('missing job-specific view diagnostics')
    if view=='AMBIT':
        # A guard denial wins over the generic missing-receipt observation.
        if diag.get('guard_rejected'):
            return abstain('guard rejection',diag['refs'])
        if diag.get('launcher')=='srun' and diag.get('no_allocation_start') and diag.get('cancelled') and diag.get('receipt_count')==0:
            return abstain('srun allocation cancelled before grant; no receipt path',diag['refs'])
        if diag.get('receipt_count')==0 and diag.get('receipt_required'):
            return abstain('no receipt',diag['refs'])
    return abstain(diag['reason'],diag['refs'])
