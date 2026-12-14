import pytest
from src.ambit.isc_campaign_job_identity import job_vertex, job_graph


def test_recycled_numeric_job_and_steps_have_distinct_vertices():
    a=job_vertex('white-lion','10',['2026-12-01T10:00:00'])
    b=job_vertex('white-lion','10',['2026-12-13T10:00:00'])
    assert a!=b
    graph=job_graph([dict(job='10',job_key=a)],{'10':['call-a']},[dict(job='10',step='1')])
    assert graph['steps']==[dict(job_key=a,step='1')]
    assert graph['owners']==[dict(job_key=a,call='call-a')]


def test_missing_time_cannot_create_global_vertex_and_conflict_is_rejected():
    assert job_vertex('white-lion','10',['Unknown']) is None
    with pytest.raises(ValueError,match='multiple SubmitTime'):
        job_vertex('white-lion','10',['2026-12-01T10:00:00','2026-12-13T10:00:00'])


def test_receipt_from_previous_use_of_same_job_number_cannot_supply_an_owner():
    from src.ambit.isc_campaign_job_identity import scoped_receipts
    stamp='2026-12-13T10:00:00'
    j=dict(job='10',job_key=job_vertex('white-lion','10',[stamp]))
    def receipt(time):
        return dict(status='received',job=10,job_snapshot=dict(rc=0,stdout='JobId=10 SubmitTime='+time))
    assert [r['status'] for r in scoped_receipts([receipt(stamp),receipt('2026-12-01T10:00:00')],[j])]==['received','unverified-job-generation']
