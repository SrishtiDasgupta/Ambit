from src.ambit.isc_q2_view_neutral import v4_submission


CALL = dict(id="c1", host="login", boot_id="a", dispatch=20, returned=30,
            executor_pid=100, result="42\n")
EXEC = dict(host="login", boot_id="a", started=25, ancestors=[100],
            executable="/usr/bin/sbatch", sequence=7, pid=101)


def test_v4_submission_uses_the_returned_id_and_unique_local_exec():
    assert v4_submission([CALL], [EXEC], "42")["exec_boot_ns"] == 25
    assert v4_submission([CALL], [EXEC], "43") is None
    assert v4_submission([CALL], [EXEC | {"boot_id": "b"}], "42") is None
    assert v4_submission([CALL], [EXEC | {"ancestors": [99]}], "42") is None
    assert v4_submission([CALL], [EXEC | {"started": 31}], "42") is None
    assert v4_submission([CALL], [EXEC | {"executable": "/usr/bin/echo"}], "42") is None


def test_v4_does_not_resolve_ambiguous_calls_or_executions():
    assert v4_submission([CALL], [EXEC, EXEC | {"sequence": 8, "pid": 102}], "42") is None
    assert v4_submission([CALL, CALL | {"id": "c2"}], [EXEC], "42") is None
    assert v4_submission([CALL | {"result": "timeout (job 42)"}], [EXEC], "42") is None
