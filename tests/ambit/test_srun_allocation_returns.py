import pytest
from src.ambit.isc_campaign_q3_submissions import allocation_message_owners

@pytest.mark.parametrize('launcher',['srun','salloc'])
@pytest.mark.parametrize('message',['job 123 queued and waiting for resources','Granted job allocation 123','job 123 has been allocated resources'])
def test_allocation_message(launcher,message):
    receipt=dict(command=f'/usr/bin/{launcher} -n 8 app',stdout=f'{launcher}: {message}\n')
    assert allocation_message_owners({'call':receipt},{'123'}, {})=={'123':'call'}

def test_non_submission_and_conflicting_calls():
    receipt=dict(command='srun app',stdout='srun: job 123 queued and waiting for resources')
    assert allocation_message_owners({'A':receipt,'B':receipt},{'123'}, {})=={}
    assert allocation_message_owners({'A':receipt},{'123'}, {'123':'B'})=={}
    for cmd in ('cat logfile','srun --jobid=123 app'):
        assert allocation_message_owners({'A':dict(receipt,command=cmd)},{'123'}, {})=={}
    assert allocation_message_owners({'A':receipt},set(), {})=={}
