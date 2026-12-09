from types import SimpleNamespace

from src.ambit.isc_q2_order import (
    _e2b_binding,
    _s1_answer,
    producer_open_precedes_submission,
    worker_completion_precedes_submission,
)


SUBMISSION = dict(verdict="unique", job="42", native_host="login",
                  native_boot_id="boot-1", exec_boot_ns=100)


def test_login_order_requires_exact_e1_job_and_same_boot():
    def joined(**changes):
        witness = dict(host="login", boot_id="boot-1", open_exit_ns=99,
                       consumer_job="42", submission=SUBMISSION)
        return producer_open_precedes_submission(**(witness | changes))

    assert joined()
    assert not joined(open_exit_ns=100)
    assert not joined(open_exit_ns=101)
    assert not joined(host="worker")
    assert not joined(boot_id="boot-2")
    assert not joined(consumer_job="43")
    assert not joined(submission=SUBMISSION | {"verdict": "ambiguous"})
    assert not joined(submission=None)


def test_worker_order_requires_scheduler_precedence_to_submission():
    def joined(**changes):
        event = dict(producer_job="41", consumer_job="42", producer_state="COMPLETED",
                     completion_latest_ns=99, submission_earliest_ns=100,
                     submission=SUBMISSION)
        return worker_completion_precedes_submission(**(event | changes))

    assert joined()
    assert not joined(completion_latest_ns=100)
    assert not joined(completion_latest_ns=None)
    assert not joined(producer_job="42")
    assert not joined(producer_state="RUNNING")
    assert not joined(consumer_job="43")
    assert not joined(submission=None)


def test_s1_never_exposes_native_order_evidence_to_the_masked_views():
    ref = dict(file="s1-replay-white-lion-login.tar.gz", member="replay/filesystem/filesystem.raw", record=9)
    answer = dict(view="AMBIT", value=[True], label="resolved", score="correct",
                  units=[dict(value=True, label="resolved", score="correct", evidence=[ref])])
    submission = SUBMISSION | {"native_host": "white-lion-login"}
    opens = {9: SimpleNamespace(result=3, flags=64, exit_boot_ns=99)}
    assert _s1_answer(answer, "42", submission, "boot-1", opens)["score"] == "correct"
    assert _s1_answer(answer, "42", submission, "boot-2", opens)["score"] == "unknown"
    for view in ("V1", "V4"):
        masked = _s1_answer(answer | {"view": view}, "42", submission, "boot-1", opens)
        assert masked["score"] == "unknown"
        assert "order_witnesses" not in masked["units"][0]


def test_e2b_requires_worker_admission_bound_to_the_exact_native_print():
    event = dict(prefix="42\n", sequence=3, pid=4, exec_boot_ns=100, time_ns=101)
    binding = SUBMISSION | dict(native_exec_sequence=3, native_pid=4, write_boot_ns=101)
    source = dict(host="login", boot="boot-1", job=42, submission_records=[event])
    decision = dict(admitted=True, binding=binding, job="42")
    arm = dict(hosts={"worker": {"decision": decision}}, native_evidence={"login": {"source": source}})
    assert _e2b_binding(arm, "worker", "42") == binding
    assert _e2b_binding(arm, "different-worker", "42") is None
    source["boot"] = "boot-2"
    assert _e2b_binding(arm, "worker", "42") is None
    source["boot"] = "boot-1"
    source["submission_records"].append(event)
    assert _e2b_binding(arm, "worker", "42") is None
