import json
import pytest
from src.ambit.isc_campaign_call_witness import argument_digest
from src.ambit.isc_q3_empty_execution import execution_witnesses, project_answers

SESSION='proc_bf954c67d214'
OWNER='chatcmpl-tool-9f99e940242dbb6f'
CASES=[
    ('chatcmpl-tool-a47ca74213fbd546','terminal',{'action':'wait'},
     {'error':'terminal is missing required argument(s): command. The tool was NOT invoked. Valid parameters: command.'},47),
    ('chatcmpl-tool-b3f234115d99779b','process_manage',{'action':'poll','session_id':SESSION},
     {'status':'running','session_id':SESSION,'pid':42},130),
    ('chatcmpl-tool-87360261edfdf95e','process_manage',{'action':'wait','session_id':SESSION},
     {'status':'exited','exit_code':2},132)]


def pair(key,name,args,value):
    return [{'role':'assistant','tool_calls':[{'id':key,'function':{'name':name,'arguments':json.dumps(args)}}]},
            {'role':'tool','name':name,'tool_call_id':key,'content':json.dumps(value)}]


@pytest.mark.parametrize('key,name,args,value,seq',CASES)
def test_slot_one_witness_without_capture(key,name,args,value,seq):
    def journal(name,args,start,end):
        return dict(tool=name,args_sha256=argument_digest(args),executor_windows=[],sessions=[],boot='b',host='login',
                    dispatch_ns=start,returned_ns=end,boundary_sequences=[start,end],end_status='ok')
    launch={'command':'srun lmp'}
    calls={OWNER:dict(journal('terminal',launch,10,12),sessions=[SESSION],executor_windows=[{'pid':42}]),
           key:journal(name,args,seq,seq+1)}
    if name=='terminal':
        calls[key]['end_status']='error'
    messages=pair(OWNER,'terminal',launch,{'session_id':SESSION,'pid':42})+pair(key,name,args,value)
    refs=execution_witnesses(calls,messages)
    assert refs[key] and OWNER not in refs
    unit={'question':'Q3','unit':[key],'views':{'AMBIT':{'label':'resolved','reason':'complete window, none credited',
                                                        'value':{'submissions':[]},'evidence':[{'file':'coverage'}]}}}
    project_answers([unit],refs)
    assert unit['views']['AMBIT']['value']['login_execs']==[]
    assert unit['views']['V1'].get('value') is None
    if name=='process_manage':
        assert not execution_witnesses({key:calls[key]},messages)
    calls[key]['executor_windows']=[{'pid':55}]
    assert key not in execution_witnesses(calls,messages)


def test_whole_answer_requires_closed_job_inventory():
    from review.isc27_v4.delegation_suite.adjudicate import compare
    row=dict(question='Q3',unit=['c'],view='V4',label='resolved',agreement='agree',
             value=dict(submissions=[],allocations=[],login_execs=[]),
             diagnostics={'empty_login_execution_witness':[{'file':'journal'}]})
    assert compare([row],{}, {'1'})[0]['adjudication']=='whole answer unverified'
    assert compare([row],{'1':('other',['accounting'])},{'1'})[0]['adjudication']=='correct'
    assert compare([row],{'1':('c',['accounting'])},{'1'})[0]['adjudication']=='wrong'
    assert compare([dict(row,value=dict(row['value'],login_execs=['sh']))],{},set())[0]['adjudication']=='wrong'


def test_wait_timeout_confirms_existing_session_for_submissions_only():
    from src.ambit.isc_q3_empty_execution import submission_dispositions
    launch = {'command': 'srun lmp'}
    wait = {'action': 'wait', 'session_id': SESSION}
    common = dict(boot='b', host='login', end_status='ok')
    calls = {
        OWNER: dict(common, tool='terminal', args_sha256=argument_digest(launch),
                    executor_windows=[{'pid':42}], sessions=[SESSION], boundary_sequences=[1,3], returned_ns=12),
        'wait': dict(common, tool='process_manage', args_sha256=argument_digest(wait),
                     executor_windows=[], sessions=[], boundary_sequences=[4,5], dispatch_ns=15)}
    owner = pair(OWNER, 'terminal', launch, {'session_id':SESSION, 'pid':42})
    for running in (True, False):
        messages = owner + pair('wait', 'process_manage', wait, {'status':'timeout','process_running':running})
        assert ('wait' in submission_dispositions(calls, messages)) == running
        assert 'wait' not in execution_witnesses(calls, messages)
