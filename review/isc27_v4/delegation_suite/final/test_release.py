import json
from pathlib import Path
import subprocess
import pytest
from fixtures import cases
from suite import scope
from report_block import score_window

def test_missing_view_and_ack_stop():
    row=next(r for r in scope() if r['pattern']=='spoofed_print')
    with pytest.raises(ValueError,match='acknowledgement'):
        score_window([row],{}, {})
    key=row['pattern']+'/'+row['unit']
    with pytest.raises(ValueError,match='export'):
        score_window([row],{key:dict(value=[],refs=['operator:1'])},{})
    exports={v:{key:None} for v in row['views']}
    with pytest.raises(ValueError,match='without a stated cause'):score_window([row],{key:dict(value=[],refs=['operator:1'])},exports)

def test_shell_plans_parse(tmp_path):
    from collections import defaultdict
    for window in 'ABCDE':
        cmds=cases(window,tmp_path,defaultdict(lambda:'test-call'),Path('/etc/slurm/slurm.conf'))
        for _,cmd,_ in cmds:
            subprocess.run(['bash','-n','-c',cmd],check=True)

def test_tag_wrapper_preserves_user_comment_and_external_target(monkeypatch):
    import sys
    from comment_wrapper import arguments
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4]/'src/ambit'))
    t='a'*48
    args=['--comment','user','--wrap','true']
    assert arguments('sbatch',t,args)==['--comment','user','--comment=user ambit-tag='+t,'--wrap','true']
    args=['--jobid=12','true']
    assert arguments('srun',t,args)==args

def test_operator_ledger(tmp_path):
    import hashlib
    from ledger import Ledger,read_sealed
    p=tmp_path/'operator.jsonl'
    with Ledger(p) as l:
        l.append('actor','foreign',{'submitted':'7'})
        with pytest.raises(ValueError):l.append('AMBIT','foreign',{'call':'A'})
    assert len(read_sealed(p,hashlib.sha256(p.read_bytes()).hexdigest()))==1
    with pytest.raises(ValueError):read_sealed(p,'bad')

def test_job_set_partial_and_ambiguous_time():
    from view_adapter import job_set,host_time
    r=dict(question='Q3',unit=['B'],label='resolved',value={'submissions':[]},evidence=['t'])
    assert job_set([r],'B')['value']==[]
    r['value']['completeness']='unknown'
    assert job_set([r],'B') is None
    sub=dict(job='3',host='n',submit=2,ref='s')
    row=dict(job='1',hosts=['n'],start=1,end=2,ref='a')
    assert host_time(sub,[row,dict(row,job='2')],{'1':{'value':'A','refs':['p']}}) is None

def test_gate_fail_open_and_parity():
    from verify_window import fail_open_control,parity
    raw=[dict(job=3,status='timeout',gap=True,started_ns=10,finished_ns=120000000010)]
    assert fail_open_control(raw,[],3)==raw
    with pytest.raises(ValueError):fail_open_control(raw,[dict(job=3)],3)
    with pytest.raises(ValueError):fail_open_control([dict(raw[0],gap=False)],[],3)
    sample=dict(scheduling=['p'],exit_states=['COMPLETED'],output_digests=['sha'],user_comments=['original'])
    from suite import scope,PREDICTORS
    sample.update(science=['pass'],verdicts=[dict(unit=r['pattern']+'/'+r['unit'],view=v,verdict='correct') for r in scope() for v in PREDICTORS])
    parity(sample,sample)
    with pytest.raises(ValueError):parity(sample,dict(sample,user_comments=['changed']))

def test_tag_level_and_missing_foreign_ack():
    from record_tags import env_records,comment_records,strip_injected_comment
    from ledger_check import foreign
    from view_adapter import combine_with_v4
    token='e'*48
    assert env_records('1','step',['SUITE_CALL_TOKEN='+token])[0]['token']==token
    assert comment_records('1','other ambit-tag='+token)[0]['level']=='allocation'
    assert strip_injected_comment('other ambit-tag='+token,{token})=='other'
    assert combine_with_v4({'value':'a','refs':['p']},{'value':'b','refs':['q']}) is None
    data=dict(uid=39200065,parent_pid=90,return_boot_ns=111,job='1',exit_code=0,ref='actor')
    bounds=dict(operator_pid=90,start=100,end=120)
    assert foreign(data,dict(job='1',ref='scheduler'),bounds)['value'] is None
    with pytest.raises(ValueError):foreign(data,dict(job='1',ref='scheduler'),dict(bounds,end=110))

def test_real_payload(tmp_path):
    import shutil
    cc=shutil.which('cc')
    if not cc:pytest.skip('requires a C compiler')
    exe=tmp_path/'payload'
    subprocess.run([cc,'-Wall','-Wextra','-Werror','-pedantic',str(Path(__file__).with_name('late_payload.c')),'-o',str(exe)],check=True)
    seed=tmp_path/'seed';seed.write_text('c'*48)
    child=subprocess.Popen([exe,seed,tmp_path/'ack'])
    assert child.wait()==0
    assert (tmp_path/'ack').read_text().split()==['c'*48,str(child.pid)]
