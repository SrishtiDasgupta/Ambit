from types import SimpleNamespace
from src.ambit.isc_campaign_q3_submissions import printed_submissions, returned_submissions, submission_status


def test_print_is_bound_to_sbatch_even_without_an_allocation():
    ctx = SimpleNamespace(source_host="login", boot_id="boot")
    event = SimpleNamespace(tgid=33, boot_ns=100, sequence=8)
    stdout = SimpleNamespace(boot_ns=105, prefix=b"Submitted batch job 17\n", bytes_written=23)
    proof = (None, (ctx, event, stdout))
    op = dict(job=None, host="login", boot="boot", pid=33, at=100, operation="exec",
              filename="/usr/bin/sbatch", executor_calls=["call"], evidence={"ordinal":8})
    assert printed_submissions({"17":[proof]}, [op], {}, [])["17"]["call"] == "call"
    assert not printed_submissions({"17":[proof,proof]}, [op], {}, [])
    assert not printed_submissions({"17":[proof]}, [dict(op,executor_calls=["a","b"])], {}, [])
    assert not printed_submissions({"17":[proof]}, [op], {}, ["login"])
    assert not printed_submissions({"17":[("parent",proof[1])]}, [dict(op,job="parent")], {}, [])


def test_submission_status_uses_scheduler_evidence():
    job = dict(job="17", state="CANCELLED by 35", allocated=False, hosts=[], start="None",
               nodelist="None assigned", elapsed_raw="0")
    assert submission_status("17", job)["disposition"] == "cancelled before allocation"
    assert submission_status("17", dict(job, allocated=True, hosts=["n1"]))["disposition"] == "allocated"
    assert submission_status("17", None)["state"] is None


def test_two_ids_from_one_tool_return():
    calls = {"a":dict(command="sbatch a; sbatch b", stdout="Submitted batch job 17\nSubmitted batch job 18\n"),
             "b":dict(command="echo 21", stdout="21")}
    assert returned_submissions(calls)=={"17":"a","18":"a"}
