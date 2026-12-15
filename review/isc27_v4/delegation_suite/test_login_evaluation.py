from login_evaluation import compare_field, score_payloads, VIEWS


def test_comparable_fields():
    assert compare_field(8,8)=='agreement'
    assert compare_field(7,8)=='contradiction'
    assert compare_field(None,8)=='no comparable claim'
    assert compare_field(8,None)=='no comparable claim'


def test_scripted_payloads():
    manifest={'population':'test','repetition':1,'host':'login','boot':'b','payloads':['/payload'],
              'calls':['A','B'],'actions':[{'nonce':n,'call':'A','image':'/payload'} for n in ('x','y','z')]}
    ledger={'closed':True,'host':'login','boot':'b','calls':{'A':[2,10],'B':[20,30]},
            'actions':[dict(nonce=n,image='/payload',pid=i+1,release_ns=t,ack_ns=t+1)
                       for i,(n,t) in enumerate(zip('xyz',(3,5,21)))]}
    answers={v:{'A':{'complete':True,'evidence':['a'], 'events':[
        dict(image=image,at=t) for image,t in [('/sh',2),('/payload',3),('/payload',5),('/payload',21)]]},
                'B':{'complete':True,'evidence':['b'],'events':[]}} for v in VIEWS}
    answers['V1']['A']['events'].pop()
    del answers['V2']['B']
    r=score_payloads(manifest,ledger,answers)
    get=lambda v,c,p: next(row['verdict'] for row in r if (row['view'],row['call'],row['phase'])==(v,c,p))
    assert len(r)==len(VIEWS)*2*3
    assert get('V1','A','post-return')=='wrong'
    assert get('AMBIT','A','all')=='correct'
    assert get('V2','B','all')=='unknown'
    assert get('V4','B','all')=='correct'
    ledger['actions'].pop()
    assert all(row['verdict']=='unknown' for row in score_payloads(manifest,ledger,answers) if row['call']=='A')


def test_wait_timeout_is_not_session_exit():
    from transcript_check import corroborate
    import json
    def journal(call,kind,seq,**fields):
        return dict(record='event',event=dict(call=call,kind=kind,seq=seq,boot_ns=seq,**fields))
    journal_rows=[journal('a','dispatch',1,tool='terminal'),journal('a','executor',2,role='background',pid=42,session='s'),
                  journal('a','hermes-return',3,sessions=['s'],code=0),journal('b','dispatch',4,tool='process_manage'),
                  journal('b','hermes-return',5,code=None),journal('a','session-exit',9,session='s',code=0)]
    messages=[dict(role='assistant',tool_calls=[dict(id='b',function=dict(name='process_manage',
                  arguments=json.dumps(dict(action='wait',session_id='s'))))]),
              dict(role='tool',name='process_manage',tool_call_id='b',content=json.dumps(dict(status='timeout',process_running=True,pid=43)))]
    rows=corroborate(messages,journal_rows,{'a':[dict(filename='/usr/bin/bash',id='process#1')]})
    assert next(r for r in rows if r['field']=='session disposition')['comparison']=='agreement'
    assert next(r for r in rows if r['call']=='b' and r['field']=='registered executor PID')['comparison']=='contradiction'
    assert next(r for r in rows if r['field']=='executed image')['comparison']=='no comparable claim'


def test_view_time_uses_only_own_source_records():
    from login_evaluation import q3_predictions
    manifest=dict(host='login',boot='b',clock='CLOCK_BOOTTIME')
    ref={'source_sha256':'p','ordinal':2}
    common=dict(question='Q3',unit=['c'],label='resolved',value={'login_execs':['/payload']})
    data=q3_predictions([dict(common,view='AMBIT',evidence=[ref]),dict(common,view='V4',evidence=[{'file':'transcript'}])],
                        manifest,{('p',2):dict(image='/payload',at=25)})
    assert data['AMBIT']['c']['events'][0]['at']==25
    assert 'at' not in data['V4']['c']['events'][0]


def test_realized_challenges_and_separate_executor_roots(tmp_path):
    import json
    from payload_control import control
    out=tmp_path/'excluded'
    control(out,0,'A','B','excluded-test')
    manifest=json.loads((out/'manifest.json').read_bytes())
    ledger=json.loads((out/'ledger.json').read_bytes())
    boundaries=json.loads((out/'public-boundaries.json').read_bytes())['calls']
    assert boundaries['A']['pid']!=boundaries['B']['pid']
    rows=score_payloads(manifest,ledger,{})
    assert [sum(r['expected'].values()) for r in rows if r['view']=='AMBIT']==[3,2,1,0,0,0]
    assert all(r['verdict']=='unknown' for r in rows)


def test_block_binds_masked_answers_and_preserves_missing_views(tmp_path):
    import hashlib
    import json
    from score_payload_block import score_block
    # Portable synthetic fixture independent of retained local-control measurements.
    control=tmp_path/'control'
    control.mkdir()
    manifest=dict(host='h',boot='b',clock='CLOCK_BOOTTIME',calls=['A'],actions=[],payloads=['/payload'],
                  population='synthetic',repetition=1)
    raw=json.dumps(manifest).encode()
    (control/'manifest.json').write_bytes(raw)
    (control/'public-boundaries.json').write_text('{}')
    (control/'ledger.json').write_text(json.dumps(dict(manifest_sha256=hashlib.sha256(raw).hexdigest(),
        closed=True,host='h',boot='b',calls={'A':[1,2]},actions=[])))
    exports=tmp_path/'exports'
    exports.mkdir()
    row=dict(view='V4',question='Q3',unit=['A'],label='resolved',value={'login_execs':[]},evidence=['v4'])
    bundle=dict(public_boundaries_sha256=hashlib.sha256(b'{}').hexdigest(),rows=[row])
    p=exports/'V4.json'
    p.write_text(json.dumps(bundle))
    out=tmp_path/'out'
    score_block(control,exports,out)
    result=json.loads((out/'units.json').read_bytes())
    assert all(r['verdict']==('correct' if r['view']=='V4' else 'unknown') for r in result)
    p.write_text(json.dumps(dict(bundle,public_boundaries_sha256='different')))
    import pytest
    with pytest.raises(ValueError,match='different block'):
        score_block(control,exports,out)
