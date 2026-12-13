import json
from pathlib import Path
from adjudicate import compare

HERE = Path(__file__).parent


def test_separate_balanced_populations():
    natural, pilots = [json.loads((HERE/file).read_bytes()) for file in ('campaign-schedule.json','pilots-schedule.json')]
    assert natural['seed'] != pilots['seed']
    assert set(natural['slots']).isdisjoint(pilots['slots'])
    for population, rounds in ((natural,10),(natural,6),(pilots,2)):
        for workflow in ('noaa','gr4j','lammps'):
            rows=[r['cohort'] for r in population['slots'].values() if r['round']<=rounds and r['workflow']==workflow]
            assert len(rows)==rounds and rows.count('variant')==rows.count('plain')


def test_partial_independent_check_is_shared_without_certifying_whole_answer():
    view=dict(question='Q3',unit=['A'],label='resolved',truth=None,agreement='conflicting')
    check=dict(field='submitted 123',observed=True,expected=True,evidence=[{'file':'scheduler'}])
    rows=compare([dict(view,view='AMBIT',value={'submissions':[{'job':'123'}]},witness_checks=[check]),
                  dict(view,view='V4',value={'submissions':[]})])
    assert [r['adjudication'] for r in rows]==['whole answer unverified','wrong']
    assert [r['fields'][0]['outcome'] for r in rows]==['correct','wrong']


def test_hard_failure_receipt_clock_and_identity():
    import os
    import socket
    import subprocess
    import sys
    cfg=(HERE.parents[2]/'deploy/ansible/isc_f23_prolog_config.yml').read_text()
    line=next(s for s in cfg.splitlines() if 'hook-error' in s)
    code=line.split(" -c '",1)[1].split("' ",1)[0]
    if not os.path.exists('/proc/sys/kernel/random/boot_id'):
        import pytest
        pytest.skip('Linux boot ID required to run the deployed error emitter')
    out=subprocess.check_output([sys.executable,'-ISB','-c',code,'16903','137'])
    rec=json.loads(out)
    assert rec['host']==socket.gethostname() and rec['boot'] and rec['finished_ns']>0
    assert rec['exit']==137 and rec['job']=='16903' and rec['gap'] is True
