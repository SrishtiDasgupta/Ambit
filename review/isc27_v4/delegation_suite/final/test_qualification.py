import pytest
from qualification import compare_pairs, check_cause, overlap, check_scheduler

def test_missing_unit_or_changed_verdict_stops():
    key=('direct_srun/allocation_creator','V4')
    assert compare_pairs({key:'correct'},{key:'correct'},{key})==[]
    assert compare_pairs({key:'correct'},{key:'wrong'},{key})==[(key,'correct','wrong')]
    assert compare_pairs({},{},{key})==[(key,None,None)]

def test_receipt_must_be_actual_cause():
    unit='missing_receipt/actual_creator'
    check_cause(unit,'AMBIT','no receipt',['receiver:3'])
    with pytest.raises(ValueError):check_cause(unit,'AMBIT','guard rejection',['guard:4'])
    with pytest.raises(ValueError):check_cause(unit,'AMBIT','no receipt',[])

def test_colocation_same_host_same_boot_and_distinct_jobs():
    def event(job,t):return dict(job=job,host='white-lion-node1',boot='b',at=t)
    a=[event('1',1),event('2',2),event('1',3),event('2',4)]
    overlap(*a)
    with pytest.raises(ValueError):overlap(*[a[0],dict(a[1],boot='old'),*a[2:]])
    with pytest.raises(ValueError):overlap(a[0],a[1],a[2],event('2',2))

def test_three_job_limit_measured_from_intervals():
    policy=dict(limit=3,partition='ambit',sharing='NO',selection='select/cons_tres')
    rows=[dict(start=0,end=5,state='COMPLETED',job=str(i)) for i in range(3)]
    assert check_scheduler(policy,rows,False)==3
    with pytest.raises(ValueError):check_scheduler(policy,rows+[dict(rows[0],job='extra')],False)
    with pytest.raises(ValueError):check_scheduler(policy,rows,True)

def test_guard_denial_is_never_relabelled_as_missing_receipt():
    from view_adapter import allocation_prediction
    d=dict(view='AMBIT',job='3',receipt_count=0,receipt_required=True,guard_rejected=True,refs=['guard:7'])
    r=allocation_prediction('AMBIT',[],'3',d)
    with pytest.raises(ValueError,match='guard rejection'):check_cause('missing_receipt/actual_creator','AMBIT',r['unknown_cause'],r['refs'])

def test_live_site_record():
    from policy import site_policy
    from pathlib import Path
    raw=Path(__file__).with_name('qualification-site.txt').read_text()
    assert site_policy(raw)['cores']==8
    with pytest.raises(ValueError):site_policy(raw.replace('|ambit|3|','|ambit|4|'))

def test_tag_export_preserves_observed_absence(tmp_path):
    import json
    from tag_export import export
    d=tmp_path/'V5-env';d.mkdir()
    (d/'issued.json').write_text('{}')
    (d/'observations.jsonl').write_text('')
    row=export('V5-env',d,[dict(unit_id='x',subject='3',level='allocation')])[0]
    assert row['prediction']['unknown_cause']=='no eligible environment tag'
    assert row['prediction']['refs']
