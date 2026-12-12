"""One-host, single-boot native tree controls."""
from types import SimpleNamespace as Record

from src.ambit.isc_campaign_worker_tree import WorkerTree
from src.ambit.schemas.process_sensor_records import ExitEvent, ForkEvent


def event(at, payload, uid, leaf):
    pid = payload.parent_pid if isinstance(payload, ForkEvent) else payload.pid
    return Record(common=Record(pid=pid, tgid=pid, boot_ns=at, sequence=at, cgroup_id=leaf, uid=uid), event=payload)


def image(pid, at, filename):
    return Record(tgid=pid, boot_ns=at, sequence=at, cgroup_id=7, uid=1000, exec_pid=pid,
                  old_pid=pid, filename=filename, filename_truncated=False)


def test_native_tree_requires_manager_and_live_chain_even_with_same_job_and_leaf():
    replay = Record(job="17", health={k: {"status": "clean"} for k in ("success", "process")},
                    evidence=lambda member, **kw: dict(member=member, **kw))
    def tree(manager, uid, filename, notices):
        rows = [event(1, ForkEvent(1, 2, manager, b'root'), uid, 5),
                event(4, ForkEvent(2, 3, b'root', b'child'), 1000, 7),
                event(5, ForkEvent(3, 4, b'child', b'grandchild'), 1000, 7),
                event(6, ForkEvent(77, 88, b'sshd', b'other'), 0, 7),
                event(9, ExitEvent(4, b'grandchild', 0), 1000, 7),
                event(11, ForkEvent(77, 4, b'sshd', b'other'), 0, 7)]
        return WorkerTree(replay, rows, [image(2, 3, filename)], notices, 20)

    notice = dict(task_pid=2, callback_ns=2, job_id=17, step_id=3, global_task_id=0)
    for filename, notices, expected in [(b"/worker", [notice], "3"),
                                        (b"/var/spool/slurmd/job17/slurm_script", [], "batch")]:
        t = tree(b"slurmstepd", 0, filename, notices)
        proof = t.place(4, 7, 8, 1000, 7)
        assert proof["step"] == expected
        assert {1, 3, 4, 5} <= {r.get("ordinal") for r in proof["evidence"]}
        assert t.place(88, 7, 8, 1000, 7) is None
        assert t.place(4, 7, 8, 1000, 6) is None
        assert t.place(4, 7, 8, 1001, 7) is None
        assert t.place(4, 8, 11, 1000, 7) is None
        assert t.place(4, 12, 12, 1000, 7) is None
        assert t.place(3, 19, 21, 1000, 7) is None
        for manager, uid in [(b"sshd", 0), (b"slurmstepd", 1000)]:
            assert tree(manager, uid, filename, notices).place(4, 7, 8, 1000, 7) is None


def test_handover_requires_matching_native_exec_before_lineage_continues():
    from src.ambit.schemas.process_sensor_records import ExecEvent
    replay = Record(job="9", health={k: {"status": "clean"} for k in ("success", "process")},
                    evidence=lambda member, **kw: dict(member=member, **kw))
    rows = [event(1, ForkEvent(1, 2, b"slurmstepd", b"root"), 0, 5),
            event(4, ForkEvent(2, 3, b"task", b"thread"), 1000, 7),
            event(5, ExitEvent(2, b"task", 0), 1000, 7),
            event(6, ExecEvent(2, 3, b"/starter", False), 1000, 7),
            event(8, ForkEvent(2, 4, b"starter", b"child"), 1000, 7)]
    rows[3].common.tgid = 2
    notice = dict(task_pid=2, callback_ns=2, job_id=9, step_id=0, global_task_id=0)
    root = image(2, 3, b"/worker")
    handover = image(2, 7, b"/starter")
    handover.old_pid = 3
    for execs, expected in (([root, handover], True), ([root], False)):
        tree = WorkerTree(replay, rows, execs, [notice], 20)
        proof = tree.place(4, 9, 10, 1000, 7)
        assert bool(proof) is expected
        if proof:
            assert {1, 3, 4, 5, 6, 7, 8} <= {p.get("ordinal") for p in proof["evidence"]}
    replay.health["process"]["status"] = "gap"
    assert WorkerTree(replay, rows, [root, handover], [notice], 20).place(2, 3, 3, 1000, 7) is None


def test_application_image_must_belong_to_current_non_null_birth():
    from src.ambit.isc_campaign_worker_tree import live_image
    old = dict(pid=4, at=10, birth=5)
    new = dict(pid=4, at=30, birth=25)
    assert live_image([old, new], 25, 27) is None
    assert live_image([old, new], None, 45) is None
    assert live_image([old, new], 25, 31) is new
    assert live_image([old, new, dict(new, birth=None, at=35)], 25, 45) is None
    assert live_image([old, new, dict(new)], 25, 45) is None
