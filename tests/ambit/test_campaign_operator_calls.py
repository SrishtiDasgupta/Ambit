from src.ambit.isc_campaign_call_witness import witnessed_views, argument_digest

def test_missing_end_suppresses_executor_and_boundary():
    rows = [dict(kind='dispatch',call='a',request='r',boot_ns=1,tool='terminal',args_sha256=argument_digest({})),
            dict(kind='executor',call='a',request='r',boot_ns=3,pid=8,begin=2,role='foreground')]
    result=witnessed_views(rows,host='login',boot='b',complete=True)['a']
    assert result['status']=='unresolved' and result['executor_windows']==[] and result['dispatch_ns'] is None

def test_incomplete_stream_never_attributes_even_complete_calls():
    rows=[dict(kind='dispatch',call='a',request='r',boot_ns=1,tool='terminal',args_sha256=argument_digest({})),
          dict(kind='hermes-return',call='a',request='r',boot_ns=3,code=0,status='success',sessions=[])]
    assert witnessed_views(rows,host='login',boot='b',complete=False)['a']['returned_ns'] is None

def test_default_reader_never_uses_legacy_or_hermes_executor(tmp_path):
    import json
    from src.ambit.isc_campaign_v4_normalize import call_inventory
    call='x'
    data=[dict(tool_call_id=call,api_request_id='req',executors=[],records=[
        dict(event=k,api_request_id='req',tool_call_id=call,boot_ns=t,host='login',boot_id='b',tool='terminal',args={},result={'exit_code':0})
        for k,t in [('dispatch',1),('hermes-return',2)]])]
    (tmp_path/'shell-receipts.json').write_text(json.dumps(data))
    manifest={'files':{'shell-receipts.json':{}},'calls':{call:{'format':'hermes-shell'},'extra':{'path':'journal/call-extra'}}}
    views,_,_=call_inventory(tmp_path,manifest)
    assert all(v['executor_windows']==[] and v['dispatch_ns'] is None for v in views.values())
    historical,_,_=call_inventory(tmp_path,manifest,historical=True)
    assert historical[call]['dispatch_ns']==1

def test_missing_background_exit_is_unknown():
    rows=[dict(kind='dispatch',call='a',request='r',tool='terminal',args_sha256='0'*64,boot_ns=1,background=True),
          dict(kind='executor',call='a',request='r',boot_ns=3,begin=2,pid=8,role='background',session='s'),
          dict(kind='hermes-return',call='a',request='r',boot_ns=4,code=0,status='running',sessions=['s'])]
    assert witnessed_views(rows,host='h',boot='b',complete=True)['a']['status']=='unresolved'
    rows.append(dict(kind='session-exit',call='a',request='r',boot_ns=5,session='s',code=17))
    assert witnessed_views(rows,host='h',boot='b',complete=True)['a']['status']=='failed'

def test_bad_harness_json_cannot_hide_missing_operator_source(tmp_path):
    from src.ambit.isc_campaign_v4_normalize import call_inventory
    (tmp_path/'shell-receipts.json').write_text('invalid json')
    manifest={'files':{'shell-receipts.json':{}},'calls':{'x':{'format':'hermes-shell'}}}
    calls,_,_=call_inventory(tmp_path,manifest)
    assert 'malformed harness receipts' in calls['x']['cross_check']
    assert calls['x']['dispatch_ns'] is None

def test_sequence_gap_in_operator_copy_invalidates_all_roots(tmp_path, monkeypatch):
    import json
    from src.ambit import isc_campaign_call_witness as witness
    # Test the content parser independently of the operator directory permission check.
    monkeypatch.setattr(witness,'private_path',lambda path:None)
    events=[dict(kind='dispatch',seq=1,call='c',request='r',tool='terminal',args_sha256='0'*64,boot_ns=1),
            dict(kind='hermes-return',seq=3,call='c',request='r',boot_ns=3,code=0,status='success',sessions=[]),
            dict(kind='finish',seq=4)]
    rows=[dict(record='enroll',trial='trial',host='login',boot='b',pid=9,uid=8,runtime_sha256=witness.RUNTIME_SHA256)]
    rows += [dict(record='event',event=e,sender_pid=9,sender_uid=8) for e in events]
    rows.append(dict(record='closed',complete=True,controller_rc=0))
    path=tmp_path/'events.jsonl'
    path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    assert witness.read_journal(path,'trial')['c']['dispatch_ns'] is None
