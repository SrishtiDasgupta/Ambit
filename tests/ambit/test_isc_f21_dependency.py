from src.ambit.isc_e1_native import dependency_check


def test_absent_dependency_needs_no_parent_completion():
    proof = dict(parent="9", parent_completed=False, submitted_script_sha256="a"*64,
                 expected_script_sha256="a"*64)
    for live in (None, "afterok:9"):
        assert dependency_check({"dependency": live}, None, proof) == (
            [], "no dependency in submission arguments")
    assert dependency_check({"dependency": None}, None, dict(proof, expected_script_sha256="b"*64))[0] == [
        "script digest"]
    assert dependency_check({"dependency": None}, "afterok:8", proof)[0] == ["dependency"]


def test_direct_submission_without_dependency_ignores_scheduler_dependency():
    from types import SimpleNamespace
    from src.ambit.isc_e1_native import binding_for

    event = SimpleNamespace(observed_argv=(b"/usr/bin/sbatch", b"--job-name=t", b"--chdir=/w", b"/w/t"),
                            sequence=1, session_id=3, uid=4, realtime_min_ns=5, realtime_max_ns=6,
                            session_pid_namespace_inode=7, boot_ns=8, tgid=9)
    witness = (SimpleNamespace(source_host="h", boot_id="b"), event, SimpleNamespace(boot_ns=10))
    scheduler = dict(job="11", host="h", alloc_sid=3, uid=4, command="/w/t", name="t", workdir="/w",
                     submit_ns=5, dependency="afterok:10")
    assert binding_for(scheduler, [witness])["verdict"] == "unique"
