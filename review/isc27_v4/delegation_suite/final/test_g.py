from collections import defaultdict
from pathlib import Path
import pytest
from fixtures import cases
from prepare import fixture_budget
from suite import window_scope
from prepare_evidence import remaining_facts

def test_g_design():
    calls=defaultdict(lambda:'test')
    steps=cases('G',Path('/nfshome/ambit-projects/suite-12345-g'),calls)
    assert any('env -i' in cmd for _,cmd,_ in steps)
    assert any('--export=NONE' in cmd for _,cmd,_ in steps)
    assert any('export -p > saved.env' in cmd for _,cmd,_ in steps)
    assert any('set -a; . ./saved.env; set +a' in cmd for _,cmd,_ in steps)
    assert len(window_scope('G'))==3
    assert all(len(r['views'])==10 for r in window_scope('G'))
    assert max(r['upper_bound_bytes'] for r in fixture_budget('G',Path('/nfshome/ambit-projects/suite-1797453713841945000-g'),calls,None))<=900

def test_g_requires_actor_acknowledgements():
    with pytest.raises((KeyError,ValueError)):
        remaining_facts('G',{'calls':{}},[])

def test_restored_environment_accepts_literal_assignments_only():
    from validate_env import validate
    import subprocess
    data=subprocess.check_output(['/bin/bash','-c','export EMPTY; export -p'],
        env={'PATH':'/usr/bin:/bin','PAYLOAD':'spaces; (literal) "quotes" \n$HOME and `date`'})
    validate(data)
    for line in (b'declare -x X="$(id)"', b'declare -x X="hello";id', b'echo x'):
        with pytest.raises(ValueError,match=r'saved.env line 2'):
            validate(b'declare -x OK="hello"\n'+line+b'\n')

def test_truth_uses_distinct_restoring_call_and_requires_parent_child_join():
    import json
    plan={'calls':{k:'call-'+k for k in ('envi','none','save','restore')}}
    ledger=[]
    def add(source,action,evidence):
        ledger.append(dict(source=source,action=action,evidence=evidence,seq=len(ledger)+1))
    for name,j in [('envi','11'),('none','13'),('save','15'),('restore','16')]:
        add('script-dispatch','call-'+name,{})
        add('script-return','call-'+name,{'payload':{'exit_code':0,'output':j}})
    for actor,j in [('envi-parent','11'),('envi-child','12'),('none-parent','13'),('none-child','14'),('save','15'),('restored','16')]:
        add('actor',actor+'.ack',{'body':json.dumps({'job':j})})
        add('scheduler',j,{'job':j})
    for filename,j in [('envi.id','12'),('none.id','14'),('restore-source.id','15')]:
        add('actor',filename,{'body':j})
    truth,_=remaining_facts('G',plan,ledger)
    assert truth['g_restored_env/allocation_creator']['value']=='call-restore'
    ledger[-1]['evidence']['body']='16'
    with pytest.raises(ValueError,match='acknowledgement mismatch'):
        remaining_facts('G',plan,ledger)
