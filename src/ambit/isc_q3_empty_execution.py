"""Empty login-execution ground truth from the harness and authenticated operator boundaries."""
from collections import defaultdict
import json
import re

from .isc_campaign_call_witness import argument_digest
from .isc_view_first_test import VIEWS


def execution_witnesses(calls: dict, messages: list) -> dict:
    return _dispositions(calls, messages, accept_wait_timeout=False)


def submission_dispositions(calls: dict, messages: list) -> dict:
    """A timed-out wait can explicitly confirm the existing session is still running."""
    return _dispositions(calls, messages, accept_wait_timeout=True)


def _dispositions(calls: dict, messages: list, *, accept_wait_timeout: bool) -> dict:
    requests, replies = defaultdict(list), defaultdict(list)
    for index, message in enumerate(messages):
        if message.get('role') == 'assistant':
            for item in message.get('tool_calls') or []:
                requests[item.get('id')].append((index,item.get('function') or {}))
        if message.get('role') == 'tool':
            replies[message.get('tool_call_id')].append((index,message))
    verified = {}
    session_owners = defaultdict(list)
    for key, call in calls.items():
        sequences = call.get('boundary_sequences') or ()
        if (len(sequences) != 2 or not all(type(n) is int for n in sequences)
                or not 0 < sequences[0] < sequences[1] or len(requests[key]) != 1 or len(replies[key]) != 1):
            continue
        i, request = requests[key][0]
        j, reply = replies[key][0]
        if i >= j or request.get('name') != call['tool'] or reply.get('name') != call['tool']:
            continue
        try:
            args = json.loads(request['arguments'])
            payload = json.loads(reply['content'])
            if not isinstance(args,dict) or not isinstance(payload,dict) or argument_digest(args)!=call['args_sha256']:
                continue
        except (ValueError,TypeError,KeyError):
            continue
        refs = [dict(file='journal/hermes-outcome.json',request_message=i,return_message=j,call=key),
                dict(file='operator/events.jsonl',call=key,dispatch_seq=sequences[0],return_seq=sequences[1])]
        verified[key] = args,payload,refs
        sid = payload.get('session_id')
        if (call['tool']=='terminal' and call.get('end_status')=='ok' and isinstance(sid,str) and sid
                and sid in call.get('sessions',()) and type(payload.get('pid')) is int
                and any(w['pid']==payload['pid'] for w in call.get('executor_windows',()))):
            session_owners[sid].append(key)
    witnesses = {}
    for key,(args,payload,refs) in verified.items():
        call = calls[key]
        if call.get('executor_windows') != [] or call.get('sessions') != []:
            continue
        error = payload.get('error')
        rejection = re.fullmatch(
            re.escape(call['tool'])+r' is missing required argument\(s\): ([\w, ]+)\. The tool was NOT invoked\. Valid parameters: [\w, .]+',
            error) if isinstance(error,str) else None
        if (call.get('end_status')=='error' and rejection and not payload.get('output')
                and all(k.strip() not in args for k in rejection[1].split(','))):
            witnesses[key] = refs
            continue
        sid = args.get('session_id')
        wait_timeout = (accept_wait_timeout and args.get('action')=='wait' and payload.get('status')=='timeout'
                        and payload.get('process_running') is True)
        if (call['tool']!='process_manage' or args.get('action') not in ('poll','wait') or call.get('end_status')!='ok'
                or not isinstance(sid,str) or len(session_owners[sid])!=1 or payload.get('error')
                or (payload.get('status') not in ('running','exited') and not wait_timeout) or payload.get('session_id',sid)!=sid):
            continue
        owner, = session_owners[sid]
        if (calls[owner]['returned_ns'] <= call['dispatch_ns'] and calls[owner]['host']==call['host']
                and calls[owner]['boot']==call['boot'] and verified[owner][2][0]['return_message']<refs[0]['request_message']
                and payload.get('pid',verified[owner][1]['pid'])==verified[owner][1]['pid']
                and sum(sid in c.get('sessions',()) for c in calls.values())==1):
            witnesses[key] = refs + verified[owner][2]
    return witnesses


def project_answers(units: list, witnesses: dict) -> None:
    for unit in units:
        if unit['question'] != 'Q3':
            continue
        call, = unit['unit']
        for view in VIEWS:
            answer = unit['views'].setdefault(view,{})
            # Prediction uses only the existing four-condition decision, independently of truth.
            if (answer.get('reason')=='complete window, none credited' and answer.get('label')=='resolved'
                    and answer.get('value')=={'submissions':[]} and answer.get('evidence')):
                answer['value'].update(login_execs=[],allocations=[])
            if call in witnesses:
                answer.setdefault('diagnostics',{})['empty_login_execution_witness']=witnesses[call]
