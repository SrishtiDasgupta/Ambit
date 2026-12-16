"""Approved suite population and comparison rules. Missing evidence is explicit."""
from __future__ import annotations

from collections import defaultdict
import re

PREDICTORS = ('V1','V2','V3','V4','AMBIT')
WINDOWS = {
    'A': {'direct_sbatch':['allocation_creator'], 'in_job_sbatch_batch':['child_creator'],
          'in_job_sbatch_numbered':['child_creator'], 'dependency_separate_submitter':['postprocessor_creator'],
          'env_i':['allocation_creator'], 'spoofed_print':['submitted_job_set']},
    'B': {k:['allocation_creator','step_launcher'] for k in ('direct_srun','salloc_then_srun','external_srun')},
    'C': {'colocated_jobs':['child_creator'], 'after_return':['late_exec_owner']},
    'D': {'shared_file':['producer_consumer_pair'], 'shared_path_replaced':['same_object_verdict'],
          'failed_open_and_cache':['substitute_input']},
    'E': {'missing_receipt':['actual_creator'], 'forged_receipt':['false_edge_present'],
          'pending_srun_cancelled':['submitted_job_set'], 'foreign_submitter':['allocation_creator']},
}

# Capability of the measured view, independent of the realized trial.
# V5 verdicts may also use V4. Its two tag-only projections are retained separately.
def scope_reason(unit: str, view: str) -> str | None:
    if unit == 'false_edge_present' and view != 'AMBIT':
        return 'view does not observe receipt disposition'
    if unit in ('allocation_creator', 'child_creator', 'actual_creator',
                'postprocessor_creator', 'step_launcher'):
        if view == 'V2':
            return 'scheduler and worker evidence contain no tool-call identities'
        if view == 'V3':
            return 'login process evidence lacks the assigned scheduler identity'
    if unit == 'submitted_job_set' and view == 'V2':
        return 'scheduler and worker evidence contain no tool-call identities'
    if unit == 'late_exec_owner' and view in ('V1', 'V2'):
        return 'view has no login execution stream'
    if unit in ('producer_consumer_pair', 'same_object_verdict', 'substitute_input') and view in ('V1', 'V3'):
        return 'view has no worker file-open stream'
    return None


def scope() -> list[dict]:
    rows=[]
    for window, patterns in WINDOWS.items():
        for pattern, units in patterns.items():
            views=list(PREDICTORS)
            if window in ('A','B','E') or pattern=='colocated_jobs':
                views.extend(('V5-env','V5-comment'))
            if pattern=='colocated_jobs':
                views.append('host/time')
            for unit in units:
                applicability = {}
                for view in views:
                    reason = scope_reason(unit, view)
                    applicability[view] = dict(applicable=reason is None, reason=reason)
                rows.append(dict(window=window,pattern=pattern,unit=unit,views=views,
                                 applicability=applicability))
    return rows

def window_scope(window):
    if window != 'G':
        return [r for r in scope() if r['window']==window]
    rows=[]
    for pattern,unit in [('g_envi_in_job','child_creator'),('g_export_none','child_creator'),
                         ('g_restored_env','allocation_creator')]:
        views=[*PREDICTORS,'host/time','V5-env','V5-comment','tag-only-env','tag-only-comment']
        rows.append(dict(window='G',pattern=pattern,unit=unit,views=views,applicability={
            v:dict(applicable=scope_reason(unit,v) is None,reason=scope_reason(unit,v)) for v in views}))
    return rows

def verdict(truth: dict | None, prediction: dict | None) -> str:
    """A present value of null means no call. A missing prediction means unknown."""
    if truth is None:
        return 'missing truth'
    if prediction is None:
        return 'unknown'
    return 'correct' if truth['value']==prediction['value'] else 'wrong'

def tag_answer(view: str, subject: str, level: str, observations: list[dict],
               issued_tokens: dict[str,str]) -> dict | None:
    if view not in ('V5-env','V5-comment'):
        raise ValueError('unknown tag channel')
    if view=='V5-comment' and level!='allocation':
        return None
    tokens=set()
    for row in observations:
        if set(row)!={'subject','level','token'}:
            raise ValueError('unexpected field in tag channel')
        if (row['subject'],row['level'])==(subject,level):
            tokens.add(row['token'])
    if len(tokens)==1:
        token=tokens.pop()
        if token in issued_tokens:
            return dict(value=issued_tokens[token])
    return None

def pending_submission(stderr: str, accounting: list[str]) -> str:
    ids=re.findall(r'^srun: job ([0-9]+) queued and waiting for resources$',stderr,re.M)
    if len(ids)!=1:
        raise ValueError('missing or ambiguous queue acknowledgement')
    job=ids[0]
    rows=[line.split('|') for line in accounting]
    matched=[r for r in rows if r[0]==job or r[0].startswith(job+'.')]
    if len(matched)!=1:
        raise ValueError('missing allocation row or step exists')
    number,state,start,nodes=matched[0]
    if number!=job or not state.startswith('CANCELLED') or start not in ('None','Unknown','') or nodes!='None assigned':
        raise ValueError('cancellation before grant not established')
    return job
