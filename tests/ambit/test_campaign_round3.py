from src.ambit.isc_campaign_public_inputs import question_units


def test_all_process_model_and_certified_absence():
    routes = {"input": {"/input": "project"}}
    base = dict(job="42",host="n",boot="b",pid=3,birth=1,tree={"step":"batch","evidence":[{"ordinal":1}]})
    op = dict(base,operation="open",at=2,path="/input",host_path="/input",success=True,
              read=True,evidence={"ordinal":2},application=False)
    units = question_units("42", routes, [op], [], {}, all_processes=True)
    assert set(units[0]["views"]) == {"AMBIT","V2","V4"}
    proof = {"AMBIT":[{"member":"replay/capture-terminal.json"}]}
    unit, = question_units("42", routes, [], [], {}, coverage=proof)
    assert unit["views"]["AMBIT"]["value"] == {"status":"not opened"}
    assert "V4" not in unit["views"]
    unwitnessed = dict(op, read=False)
    unit, = question_units("42", routes, [unwitnessed], [], {}, coverage=proof)
    assert "AMBIT" not in unit["views"]


def test_drain_includes_pending_and_completing():
    from src.ambit.isc_campaign_trial_lifecycle import drain
    pending = iter([["41","42"], ["42"], []])
    cancellations = []
    drain(10, queue=lambda:next(pending), cancel=cancellations.extend, clock=lambda:11, sleep=lambda _:None)
    assert cancellations == ["41","42","42"]


def test_submission_time_limit_receipts():
    from pathlib import Path
    from runpy import run_path
    matches=run_path(str(Path(__file__).resolve().parents[2] /
        'review/isc27_v4/stage_campaign/round1/storage/time_limits.py'))['matches']
    job=dict(partition='ambit',time_limit_raw='3',submission_time_limit=['3.0','3.0','4.0'])
    assert matches(job,4)
    assert not matches(job,20)
    assert not matches(dict(job,submission_time_limit=None),4)
    assert not matches(dict(job,time_limit_raw='2'),4)
    assert not matches(dict(job,submission_time_limit=['2.0','3.0','4.0']),4)
    for omitted in ('nil','4294967294.0'):
        assert matches(dict(job,time_limit_raw='4',submission_time_limit=[omitted,'4.0','4.0']),4)


def test_user_request_above_ceiling_never_allocated():
    from pathlib import Path
    from runpy import run_path
    matches=run_path(str(Path(__file__).resolve().parents[2] /
        'review/isc27_v4/stage_campaign/round1/storage/time_limits.py'))['matches']
    job=dict(partition='ambit',time_limit_raw='30',submission_time_limit=['30.0','30.0','20.0'],
             state='CANCELLED by 39200065',nodes='None assigned',slurm_start='None',elapsed_raw='0')
    assert matches(job,20)
    assert not matches(dict(job,nodes='white-lion-node1'),20)
    assert not matches(job,4)
    assert not matches(dict(job,submission_time_limit=['nil','30.0','20.0']),20)
