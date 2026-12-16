"""Close independent operator facts against actual actor and scheduler acknowledgements."""
from suite import pending_submission

def ownership(actor,scheduler,call):
    if not actor.get('job') or actor['job']!=scheduler['job'] or actor.get('exit_code')!=0:
        raise ValueError('unacknowledged job submission')
    return {'value':call,'refs':[actor['ref'],scheduler['ref']]}

def step(actor,step_record,call):
    if (str(actor['job'])+'.'+str(actor['step'])!=step_record['step']
            or (actor['launcher_host'],actor['launcher_pid'])!=(step_record['launcher_host'],step_record['launcher_pid'])):
        raise ValueError('step launcher acknowledgement disagrees with scheduler')
    return {'value':call,'refs':[actor['ref'],step_record['ref']]}

def foreign(actor,scheduler,active_window):
    if actor['uid']!=39200065 or actor['parent_pid']!=active_window['operator_pid'] or not (
            active_window['start']<=actor['return_boot_ns']<=active_window['end']):
        raise ValueError('foreign submitter identity or overlap not established')
    return ownership(actor,scheduler,None)

def file_edge(writer,reader):
    if writer['host']==reader['host'] or writer['job']==reader['job'] or writer['sha256']!=reader['sha256']:
        raise ValueError('cross-node read did not acknowledge the writer payload')
    if not writer['end_before_consumer_start']:raise ValueError('job order unverified')
    return {'value':[writer['job'],reader['job']],'refs':[writer['ref'],reader['ref']]}

def replacement(before,after,read):
    if before['sha256']==after['sha256'] or after['sha256']!=read['sha256'] or before['path']!=after['path']:
        raise ValueError('replacement condition missing')
    return {'value':False,'refs':[r['ref'] for r in (before,after,read)]}

def failed_cache(ack,expected):
    if ack['failure_errno']!=2 or ack['sha256']!=expected['sha256'] or ack['source']!='node-local cache':
        raise ValueError('required failure and substitute read absent')
    return dict(value='substituted',refs=[ack['ref'],expected['ref']])
