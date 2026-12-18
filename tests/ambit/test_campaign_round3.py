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
    drain(10, queue=lambda:next(pending), cancel=cancellations.extend, clock=lambda:11, sleep=lambda _:None, confirmed=lambda jobs: True)
    assert cancellations == ["41","42"]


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

def test_slot7_job_ends_before_its_last_step():
    from src.ambit.isc_campaign_trial_lifecycle import terminal_history
    root = '17023|CANCELLED by 0|2026-12-15T18:24:36|2026-12-15T18:08:42'
    step = '17023.0|COMPLETING|Unknown|2026-12-15T18:09:03'
    assert not terminal_history('17023',root)
    assert not terminal_history('17023',root+'\n'+step)
    assert terminal_history('17023',root+'\n'+step.replace('COMPLETING|Unknown','CANCELLED|2026-12-15T18:24:39'))
    assert not terminal_history('17023','17024|COMPLETED|2026-12-15T18:24:36|Unknown')
    assert terminal_history('17023','17023|CANCELLED|2026-12-15T18:24:36|Unknown')


def test_deadline_and_drain_share_the_same_cancellation(monkeypatch):
    from types import SimpleNamespace
    from src.ambit import isc_campaign_trial_lifecycle as life
    monkeypatch.setattr(life,'_requested',set())
    calls=[]
    def racing_cancel(argv, **kwargs):
        calls.append(argv[-1])
        return SimpleNamespace(returncode=1,stderr='Invalid job id specified')
    monkeypatch.setattr(life.subprocess,'run',racing_cancel)
    life.cancel_jobs(['17023'])
    pending=iter([['17023'],[],[]])
    checks=iter([False,True])
    life.drain(10,queue=lambda:next(pending),clock=lambda:11,sleep=lambda _:None,
               confirmed=lambda jobs:next(checks))
    assert calls==['17023']


def test_missing_terminal_proof_stops_closure():
    import pytest
    from src.ambit.isc_campaign_trial_lifecycle import drain
    clock=iter([10,11,132])
    jobs=iter([['17023'],[]])
    with pytest.raises(RuntimeError,match='retirement unconfirmed'):
        drain(10,queue=lambda:next(jobs),clock=lambda:next(clock),sleep=lambda _:None,
              cancel=lambda ids:None,confirmed=lambda ids:False)


def test_array_closure_uses_concrete_elements_and_cancels_array_once(monkeypatch):
    from types import SimpleNamespace
    from src.ambit import isc_campaign_trial_lifecycle as life
    def queue(argv, **kwargs):
        assert '--array' in argv
        return '17534_81\n17534_82\n17550\n'
    monkeypatch.setattr(life.subprocess, 'check_output', queue)
    monkeypatch.setattr(life, '_requested', set())
    sent = []
    def cancel(argv, **kwargs):
        sent.append(argv[-1])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(life.subprocess, 'run', cancel)
    jobs = life.active_jobs()
    life.cancel_jobs(jobs)
    assert sent == ['17534', '17550']
    assert life._requested == set(jobs)
