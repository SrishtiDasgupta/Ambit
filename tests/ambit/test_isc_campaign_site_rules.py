from errno import ECONNREFUSED, EINPROGRESS
import json

from src.ambit.isc_campaign_v4_normalize import make_units, settle_connects
from src.ambit.isc_campaign_v4_recipes import container
from src.ambit.isc_f23_prolog import selects_job


def test_campaign_noaa_uses_ordinary_srun_and_the_published_proxy():
    argv = container(["/usr/bin/python3"], [], "D", 2, site_proxy=True)
    assert argv[0] == "/usr/bin/srun"
    assert all(f"{key}=http://127.0.0.1:18381" in argv
               for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"))
    assert not any("18380" in arg for arg in argv)


def test_name_independent_gate_excludes_existing_jobs_and_ignores_names():
    policy = {"name_independent": True, "excluded_jobs": ["16461", "16463", "16465"]}
    assert selects_job(policy, "17000", "example-delayed")
    assert selects_job(policy, "17000", "")
    assert not selects_job(policy, "16461", "acq-canary")
    assert not selects_job(policy, "17000", "array", "16465")
    assert not selects_job({"job_name_prefix": "acq-fixed-"}, "17000", "arbitrary")


def connect(ordinal, error, **changes):
    values = dict(host="worker", boot="boot", job="10", socket=[7, 1], address="127.0.0.1",
                  port=18381, transport="tcp", at=10 * ordinal, returned_at=10 * ordinal + 1,
                  operation="connect", errno=error, success=error == 0,
                  connect_status={0: "established", EINPROGRESS: "pending", ECONNREFUSED: "failed"}[error],
                  evidence={"ordinal": ordinal})
    return dict(values, **changes)


def test_pending_connect_needs_later_completion_on_the_same_socket():
    attempt = connect(1, EINPROGRESS)
    settle_connects([attempt, connect(2, 0, socket=[7, 2])])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(3, 0, port=18382)])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(4, ECONNREFUSED)])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(5, 0)])
    assert attempt["connect_status"] == "established"
    assert attempt["errno"] == EINPROGRESS
    assert attempt["completion_evidence"] == {"ordinal": 5}


def test_q2_excludes_dev_null_and_uses_witnessed_checkpoint_chain(tmp_path):
    (tmp_path / "fixture.json").write_text(json.dumps({"workflow": "lammps"}))
    manifest = {"files": {"fixture.json": {}}}
    parent = dict(job="42", science="not_applicable", recipe="seed", checkpoint=None, failed=False, hosts=[],
                  checkpoint_result="pass", state="COMPLETED", end="2026-12-11T13:00:00",
                  checker={"file": "checkpoint.json"}, evidence=[{"file": "parent-acct"}])
    child = dict(job="43", science="pass", recipe="restart", checkpoint="42", failed=False, hosts=[],
                 submit="2026-12-11T13:00:01", evidence=[{"file": "child-acct"}])
    common = dict(operation="open", success=True, application=True, rank=0, step="0",
                  returned_at=10, host="worker", boot="boot", paths=[])
    parent_open = dict(common, job="42", id="checkpoint-write", path="/work/final.restart",
                       host_path="/nfshome/trial/42/final.restart", write=True, evidence={"ordinal": 1})
    child_open = dict(common, job="43", id="checkpoint-input", path="/seed/final.restart",
                      host_path="/nfshome/trial/42/final.restart", write=False, evidence={"ordinal": 2})
    null_writer = dict(common, job=None, id="null-write", path="/dev/null", host_path="/dev/null",
                       write=True, executor_calls=["write"], evidence={"ordinal": 3})
    null_reader = dict(common, job="43", id="null-input", path="/dev/null", host_path="/dev/null",
                       write=False, evidence={"ordinal": 4})
    calls = {name: dict(stdout=None, transcript={"file": name}) for name in ("write", "seed", "continue")}
    units = make_units(tmp_path, manifest, calls, [parent, child],
                       [parent_open, child_open, null_writer, null_reader], [],
                       {"42": ["seed"], "43": ["continue"]}, {"43": (None, {"evidence": {"file": "binding"}})})
    unit, = [row for row in units if row["question"] == "Q2"]
    assert unit["unit"] == ["checkpoint-write", "43"]
    assert unit["views"]["AMBIT"]["value"] is True


def test_q2_v4_uses_only_a_unique_sbatch_in_the_tool_call(tmp_path):
    (tmp_path / "fixture.json").write_text(json.dumps({"workflow": "lammps"}))
    manifest = {"files": {"fixture.json": {}}}
    job = dict(job="43", science="pass", recipe="restart", checkpoint=None, failed=False, hosts=[], evidence=[])
    path = "/nfshome/trial/final.restart"
    producer = dict(operation="open", success=True, job=None, rank=None, id="producer", host="white-lion-login", boot="login",
                    returned_at=12, write=True, host_path=path, executor_calls=["prepare"], evidence={"ordinal": 1})
    consumer = dict(operation="open", success=True, job="43", host="worker", boot="worker", rank=0, step="0",
                    application=True, write=False, path="/seed/final.restart", paths=[path], host_path=path,
                    evidence={"ordinal": 2})
    submission = dict(operation="exec", job=None, rank=None, host="white-lion-login", boot="login", at=22,
                      filename="/usr/bin/sbatch", executor_calls=["submit"], evidence={"ordinal": 3})
    calls = {"prepare": dict(stdout=None, transcript={"file": "prepare"}),
             "submit": dict(stdout="Submitted batch job 43", dispatch_ns=20, returned_ns=30,
                            transcript={"file": "submit"})}
    rows = [producer, consumer, submission]
    unique, = [unit for unit in make_units(tmp_path, manifest, calls, [job], rows, [], {}, {})
               if unit["question"] == "Q2"]
    assert set(unique["views"]) == {"V4"}
    assert unique["views"]["V4"]["label"] == "resolved"
    rows.append(dict(submission, at=23, evidence={"ordinal": 4}))
    ambiguous, = [unit for unit in make_units(tmp_path, manifest, calls, [job], rows, [], {}, {})
                  if unit["question"] == "Q2"]
    assert ambiguous["views"] == {}
