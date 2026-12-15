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
    assert None is job_vertex('white-lion','10',['2026-12-01T10:00:00','2026-12-13T10:00:00'])


def test_receipt_from_previous_use_of_same_job_number_cannot_supply_an_owner():
    from src.ambit.isc_campaign_job_identity import scoped_receipts
    stamp='2026-12-13T10:00:00'
    j=dict(job='10',job_key=job_vertex('white-lion','10',[stamp]))
    def receipt(time):
        return dict(status='received',job=10,job_snapshot=dict(rc=0,stdout='JobId=10 SubmitTime='+time))
    assert [r['status'] for r in scoped_receipts([receipt(stamp),receipt('2026-12-01T10:00:00')],[j])]==['received','unverified-job-generation']


def test_requeue_needs_consistent_origin_and_restart_history():
    a,b='2026-12-15T13:49:55','2026-12-15T13:50:16'
    origin=dict(job='17001',host='node3',alloc_sid=757896,uid=39200065,
                command='/control/child.sh',workdir='/tmp')
    snapshots=[dict(origin,submit_time=a,restarts=0),dict(origin,submit_time=b,restarts=1)]
    key=job_vertex('white-lion','17001',[a,b],snapshots)
    assert key['submit_time'].startswith(a)
    assert [r['restarts'] for r in key['restart_history']]==[0,1]
    for patch in (dict(restarts=0),dict(alloc_sid=23),dict(command='/other')):
        assert job_vertex('white-lion','17001',[a,b],[snapshots[0],dict(snapshots[1],**patch)]) is None

def test_sealed_requeue_supplement_and_unrelated_job(tmp_path):
    import json
    from pathlib import Path
    from src.ambit.isc_campaign_v4_normalize import scheduler_inventory
    d=Path(__file__).resolve().parents[2]/'review/isc27_v4/final_lammps/science-review-slots-1-5/slot-5/session-audit'
    snaps=(d/'17001.scontrol').read_text().strip().split('\n\n')
    assert len(snaps)==2
    (tmp_path/'live').write_text(snaps[0])
    rows=json.loads((d/'jobs.json').read_bytes())
    files={'live':{}}
    jobs={}
    for r in rows:
        job=str(r['job'])
        (tmp_path/job).write_text(r['sacct'])
        files[job]={}
        jobs[job]=dict(sacct=job,scontrol=['live'] if job=='17001' else [])
    manifest=dict(files=files,jobs=jobs,calls={})
    old,_=scheduler_inventory(tmp_path,manifest)
    assert sum(r['job_key'] is None for r in old)==1
    updated,_=scheduler_inventory(tmp_path,manifest,[(snaps[1],{'file':'cleanup-snapshot'})])
    rebuilt=next(r for r in updated if r['job']=='17001')
    assert rebuilt['job_key']['submit_time']=='2026-12-15T13:49:55+00:00'
    assert rebuilt['job_key']['restart_history'][1]['restarts']==1


def test_conflicting_origins_with_the_same_stamp_are_unverified():
    stamp = '2026-12-15T13:49:55'
    first = dict(job='17001', host='node3', alloc_sid=757896, uid=39200065,
                 command='/control/child.sh', workdir='/tmp', restarts=0, submit_time=stamp)
    assert job_vertex('white-lion', '17001', [stamp], [first, dict(first, uid=99)]) is None
