from src.ambit.isc_transitive_scope import decide


def scope(kind, subject, host):
    return {"kind": kind, "subject": subject, "host": host}


def binding(job, host):
    return {"job": job, "verdict": "unique", "candidates": [{"host": host, "sequence": 1}],
            "native_host": host, "native_exec_sequence": 1}


def test_rank_zero_on_compute_and_three_levels_across_hosts():
    controller = scope("controller", "control", "login")
    first = decide("101", [(controller, binding("101", "login"))], {})
    second = decide("102", [(scope("slurm-job", "101", "node3"), binding("102", "node3"))], {"101": first})
    third = decide("103", [(scope("slurm-job", "102", "node5"), binding("103", "node5"))],
                   {"101": first, "102": second})
    assert first["chain"] == ["101"]
    assert second["chain"] == ["101", "102"]
    assert third["chain"] == ["101", "102", "103"]


def test_outside_and_unadmitted_scopes_are_flagged():
    assert decide("101", [], {})["reason"] == "submitter-scope-unproven"
    result = decide("101", [(scope("slurm-job", "99", "node1"), binding("101", "node1"))], {})
    assert result["reason"] == "source-job-not-admitted"
    assert result["admitted"] is False


def test_duplicate_print_or_scheduler_disagreement_fails_closed():
    controller = scope("controller", "control", "login")
    receipt = binding("101", "login")
    assert decide("101", [(controller, receipt), (controller, receipt)], {})["reason"] == "ambiguous-native-print"
    bad = dict(receipt, verdict="disagreement")
    assert decide("101", [(controller, bad)], {})["reason"] == "scheduler-cross-check-disagreement"


def test_repeated_job_and_mismatched_host_are_rejected():
    controller = scope("controller", "control", "login")
    assert not decide("101", [(controller, binding("101", "node1"))], {})["admitted"]
    assert not decide("101", [(controller, binding("101", "login"))], {"101": {"admitted": True}})["admitted"]


def test_live_reader_does_not_consume_metadata_during_archive_publication(tmp_path):
    import fcntl
    import hashlib
    import os

    import pytest

    from src.ambit.isc_transitive_scope import read_published

    path = tmp_path / "commit.json"
    key = hashlib.sha256(os.fsencode(path.name)).hexdigest()
    lock = tmp_path / f".archive-publish-{key}.lock"
    path.write_bytes(b"complete\n")
    with lock.open("xb") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            read_published(path, os.geteuid())
    assert read_published(path, os.geteuid()) == b"complete\n"


def test_satisfied_dependency_uses_independent_pending_snapshot_and_keeps_disagreements():
    import pytest
    from src.ambit.isc_transitive_scope import scheduler_with_dependency

    pending = dict(job="102", host="node1", alloc_sid=19, uid=1000, name="child", command="/root/child",
                   workdir="/root", submit_ns=120, dependency="afterok:101", state="PENDING")
    live = dict(pending, dependency=None, state="RUNNING")
    result = scheduler_with_dependency(live, pending)
    assert result["dependency"] == "afterok:101"
    assert result["live_dependency"] is None
    with pytest.raises(ValueError):
        scheduler_with_dependency(dict(live, dependency="afterok:91"), pending)
    with pytest.raises(ValueError):
        scheduler_with_dependency(dict(live, alloc_sid=22), pending)
