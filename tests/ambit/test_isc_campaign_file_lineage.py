from errno import ENOENT, EINPROGRESS

from src.ambit.isc_campaign_file_lineage import file_lineage, open_access, staged_miss


def call(begin, end):
    return dict(host="login", boot="login-boot", dispatch_ns=begin, returned_ns=end)


def opened(**fields):
    attrs = dict(operation="open", success=True, host="node1", boot="worker-boot",
                 path="/data/output", object_id=[1, 2, 8, 1, 765], regular=True, evidence={"ordinal": 1})
    return dict(attrs, **fields)


def test_file_lineage_uses_cross_call_order_and_same_host_file_identity():
    writer = opened(call="A", job="40", at=11, returned_at=12, write=True, mutation=True)
    reader = opened(call="B", job="41", at=14, read=True, path="/mnt/output", evidence={"ordinal": 2})
    calls = {"A": call(1, 3), "B": call(4, 9)}
    row, = file_lineage([reader, writer], calls, {})
    assert row["reason"] is None
    assert row["unit"][:3] == ["A", "B", "41"]
    assert file_lineage([dict(reader, call="A"), writer], calls, {}) == []
    assert file_lineage([dict(reader, object_id=[1, 2, 8, 1, 766]), writer], calls, {}) == []
    assert file_lineage([dict(reader, regular=False), writer], calls, {}) == []
    assert file_lineage([dict(reader, path="/code/site-packages/package.py"), writer], calls, {}) == []


def test_cross_host_path_requires_same_shared_path_and_witnessed_order():
    path = "/shared/output"
    writer = opened(call="A", job="40", at=11, returned_at=12, write=True, mutation=True,
                    resolved_host_path=path, shared_path=True)
    reader = opened(call="B", job="41", host="node2", boot="other-boot", at=4, read=True,
                    resolved_host_path=path, shared_path=True)
    calls = {"A": call(1, 3), "B": call(4, 9)}
    jobs = {"40": {"end": "2026-12-11T12:00:00", "evidence": [{"file": "parent"}]},
            "41": {"submit": "2026-12-11T12:00:01", "evidence": [{"file": "child"}]}}
    assert file_lineage([writer, reader], calls, jobs, require_identity=False)[0]["reason"] is None
    assert file_lineage([writer, reader], calls, {})[0]["reason"] == "Producer-to-consumer order unavailable"
    assert file_lineage([writer, dict(reader, shared_path=False)], calls, jobs) == []
    assert file_lineage([writer, dict(reader, regular=None)], calls, jobs)[0]["reason"] == "Regular-file type unavailable"


def test_write_access_alone_does_not_prove_a_write_or_regular_file():
    assert open_access(1) == (False, True, False, False)
    assert open_access(0o301) == (False, True, True, True)
    assert open_access(0o200000) == (False, False, False, False)
    writer = opened(call="A", job=None, at=10, returned_at=11, write=True, mutation=False)
    reader = opened(call="B", job="41", at=20, read=True)
    row, = file_lineage([writer, reader], {"A": call(1, 2), "B": call(3, 5)}, {})
    assert row["reason"] == "Writable open without a witnessed creation, truncation or write"


def test_not_staged_uses_attempt_by_same_rank_and_boot_after_enoent():
    scope = dict(job="42", step="0", rank=2, host="node1", boot="boot-a")
    opened = dict(scope, errno=ENOENT, returned_at=23, pid=1)
    attempt = dict(scope, at=41, errno=EINPROGRESS, pid=2)
    assert staged_miss([opened], [attempt]) == (opened, attempt)
    assert staged_miss([opened], [dict(attempt, rank=3), dict(attempt, boot="boot-b"),
                                  dict(attempt, at=22)]) is None


def test_exit_order_requires_same_writer_lifetime_and_precedes_bound_sbatch():
    path = "/shared/output"
    writer = opened(call="A", job=None, pid=20, birth=3, at=11, returned_at=12,
                    write=True, mutation=True, resolved_host_path=path, shared_path=True)
    reader = opened(call="B", job="41", host="node2", boot="other-boot", at=4, read=True,
                    resolved_host_path=path, shared_path=True)
    exited = dict(operation="exit", job=None, host="node1", boot="worker-boot", pid=20,
                  birth=3, at=13, evidence={"ordinal": 2})
    submission = dict(operation="exec", filename="/usr/bin/sbatch", host="node1",
                      boot="worker-boot", at=14, evidence={"ordinal": 3})
    calls = {"A": call(1, 3), "B": call(4, 9)}
    for candidate in (dict(exited, at=14), dict(exited, at=15), dict(exited, birth=8),
                      dict(exited, boot="previous-boot"), dict(exited, host="node2")):
        unresolved, = file_lineage([writer, reader, candidate], calls, {}, exit_submissions={"41": submission})
        assert unresolved["reason"] == "Producer-to-consumer order unavailable"
    resolved, = file_lineage([writer, reader, exited], calls, {}, exit_submissions={"41": submission}, require_identity=False)
    assert resolved["reason"] is None
    assert resolved["evidence"][-2:] == [exited["evidence"], submission["evidence"]]


def test_unplaced_reader_keeps_unknown_file_dependency_without_guessing_call():
    writer = opened(call="A", job="40", at=11, returned_at=12, write=True, mutation=True)
    reader = opened(call=None, job="41", at=14, read=True, evidence={"ordinal": 2})
    result, = file_lineage([writer, reader], {"A": call(1, 3)}, {}, include_unplaced=True)
    assert result["unit"][:3] == ["A", None, "41"]
    assert result["reason"] and result["evidence"] == [writer["evidence"], reader["evidence"]]
