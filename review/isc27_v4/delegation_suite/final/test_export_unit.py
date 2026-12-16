from pathlib import Path
import pytest
from export_unit import prediction


@pytest.mark.parametrize('window', [
    dict(host='login', boot='other', dispatch_ns=1, returned_ns=12),
    dict(host='other', boot='boot', dispatch_ns=1, returned_ns=12),
    dict(host='login', boot='boot', dispatch_ns=1, returned_ns=None),
])
def test_window_join_requires_a_comparable_closed_window(window):
    root = Path('/project')
    data = dict(rows=[], calls={'A':window}, operations=[
        dict(operation='exec', filename='/project/declared-payload', pid=7, host='login',
             boot='boot', at=8, evidence='exec:8')])
    result = prediction('V4','after_return/late_exec_owner',{'subject':'7'},data,root)
    assert 'unknown_cause' in result


def test_rejection_applies_only_to_the_observed_step():
    data = dict(rows=[], operations=[], bindings=[], receipts=[
        dict(status='rejected', raw=b'1 step 87 0'.hex())])
    def answer(step):
        return prediction('AMBIT','forged_receipt/false_edge_present',{'subject':step},data,Path('/project'))
    assert 'unknown_cause' in answer('88.0')
    assert answer('87.0') == {'value':False, 'refs':['AMBIT.json.gz#receipts/0']}


def test_suite_reports_specific_binding_guard():
    data = dict(rows=[], operations=[], bindings=[
        dict(job='17048', edge='E1', status='unresolved', guards=['conflicting-submission-records'])])
    result = prediction('AMBIT','direct_sbatch/allocation_creator',{'subject':'17048'},data,Path('/project'))
    assert result['unknown_cause'] == 'conflicting-submission-records'

@pytest.mark.parametrize('launcher,in_scope,expected',[
    ('sbatch',False,'no witnessed call ancestor'),
    ('srun',True,'no receipt'),
    ('sbatch',True,'no native print'),
])
def test_unresolved_allocation_cause_uses_enrolled_launcher(launcher,in_scope,expected):
    op=dict(operation='exec',filename='/usr/bin/'+launcher,argv=[launcher,'work'],argv_status='complete',
            launcher_image='node/boot/generation/1',uid=39200065,filename_truncated=False,
            host='node',boot='boot',pid=10,sid=5,exec_source_clean=True,attribution='unique',call='A')
    data=dict(rows=[],operations=[dict(op,argv=[launcher,'work' if in_scope else 'other'])],
              jobs=[dict(job='1',submitline=launcher+' work',hosts=['node'])],
              bindings=[],receipts=[])
    answer=prediction('AMBIT','direct_sbatch/allocation_creator',{'subject':'1'},data,Path('/project'))
    assert answer['unknown_cause']==expected and 'value' not in answer

def test_same_command_in_another_slurm_session_does_not_corroborate():
    op=dict(operation='exec',filename='/usr/bin/srun',argv=['srun','work'],argv_status='complete',
            launcher_image='node/boot/generation/1',uid=39200065,filename_truncated=False,
            host='node',boot='boot',pid=10,sid=6,exec_source_clean=True,attribution='unique',call='A')
    data=dict(rows=[],operations=[op],jobs=[dict(job='1',submitline='srun work',hosts=['node'])],
              allocation_sessions={'1':[dict(host='node',sid=5)]},bindings=[],receipts=[])
    answer=prediction('AMBIT','direct_srun/allocation_creator',{'subject':'1'},data,Path('/project'))
    assert answer['unknown_cause']=='no witnessed call ancestor'
