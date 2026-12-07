from src.ambit.isc_scope_attempts import decision, readiness_failures


def test_prebody_failure_is_considered_for_one_retry():
    issue = {"point": "observer-admission"}
    assert decision(1, False, [issue]) == "retry"
    assert decision(2, False, [issue]) == "stop"


def test_changes_after_start_and_unclassified_failures_stop_without_retry():
    assert decision(1, False, []) == "stop"
    assert decision(2, True, []) == "accept"


def test_admission_failure_requires_batch_exit_and_absent_scientific_step():
    result = "17|FAILED|70:0||node1\n17.batch|FAILED|70:0|1|node1\n17.extern|COMPLETED|0:0|1|node1\n"
    assert readiness_failures({"members": ("17", result)}) == [
        {"job": "17", "node": "node1", "role": "members", "point": "observer-admission"}
    ]
    assert readiness_failures({"members": ("17", result + "17.0|FAILED|70:0|1|node1\n")}) == []


def test_retry_moves_only_scope_namespace_and_preserves_input(monkeypatch, tmp_path):
    import json

    from src.ambit import isc_scope_attempts

    destination = tmp_path / "receipt"
    destination.mkdir()
    (destination / "attempts.json").write_text(json.dumps({"rows": [{
        "slot": "s2-01", "attempt": 1, "action": "retry", "jobs": {"cache": "17", "members": "18"}
    }]}))
    monkeypatch.setattr(isc_scope_attempts, "DEST", destination)
    source = tmp_path / "s2-inputs" / "s2-01"
    source.mkdir(parents=True)
    label = b"ambit-worker-profiles-isc-s2-scoped-s2-01"
    original = b'RUN = "' + label + b'"\nCASES = ("s2-01",)\n'
    (source / "control.py").write_bytes(original)

    isc_scope_attempts.prepare_retry(tmp_path, "s2-01")

    assert (source / "control.py").read_bytes() == original
    retry = source.with_name("s2-01-r2")
    assert (retry / "control.py").read_bytes() == original.replace(label, label + b"-r2")
    assert json.loads((retry / "retry-inputs-receipt.json").read_bytes())["previous_jobs"] == {
        "cache": "17", "members": "18"
    }


def test_s3_parent_admission_can_retry_but_child_admission_is_after_parent_body():
    blocked = "18|FAILED|70:0|node1\n18.batch|FAILED|70:0|node1\n"
    assert readiness_failures({"parent": ("18", blocked)}) == [
        {"job": "18", "node": "node1", "role": "parent", "point": "observer-admission"}
    ]
    completed = "17|COMPLETED|0:0|node1\n17.0|COMPLETED|0:0|node1\n17.1|COMPLETED|0:0|node1\n"
    assert readiness_failures({"parent": ("17", completed), "child": ("18", blocked)}) == []
