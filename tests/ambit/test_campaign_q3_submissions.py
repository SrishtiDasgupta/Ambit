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


def test_submission_scope_uses_verified_batch_or_numbered_launcher_owner():
    ctx = SimpleNamespace(source_host="worker", boot_id="boot")
    event = SimpleNamespace(tgid=33, boot_ns=100, sequence=8)
    stdout = SimpleNamespace(boot_ns=105, prefix=b"17\n", bytes_written=3)
    proof = ("10", (ctx, event, stdout))
    op = dict(job="10", verified_job_scope="10", tree={"step": "batch"},
              host="worker", boot="boot", pid=33, at=100, operation="exec",
              filename="/usr/bin/sbatch", executor_calls=[], evidence={"ordinal": 8})
    external = dict(op, job=None, filename="/usr/bin/srun")
    jobs = [{"job": "10"}]
    assert printed_submissions({"17": [proof]}, [op, external], {"10": ["A"]}, [], jobs)["17"]["call"] == "A"
    numbered = dict(op, tree={"step": "2"})
    assert printed_submissions({"17": [proof]}, [numbered], {"10": ["A"]}, [], jobs) == {}
    numbered["launcher_step_calls"] = ["B"]
    assert printed_submissions({"17": [proof]}, [numbered], {"10": ["A"]}, [], jobs)["17"]["call"] == "B"
    assert printed_submissions({"17": [proof]}, [dict(op, tree=None)], {"10": ["A"]}, [], jobs) == {}


def test_two_ids_from_one_tool_return():
    calls = {"a":dict(command="sbatch a; sbatch b", stdout="Submitted batch job 17\nSubmitted batch job 18\n"),
             "b":dict(command="echo 21", stdout="21")}
    assert returned_submissions(calls)=={"17":"a","18":"a"}


def test_transcript_state_uses_last_positive_job_specific_observation():
    from src.ambit.isc_campaign_q3_submissions import visible_states
    calls = {
        "poll":dict(command='squeue -j 17 -h -o "%T"',stdout="PENDING",returned_ns=5),
        "gone":dict(command='squeue -j 17 -h -o "%T"',stdout="",returned_ns=6),
        "acct":dict(command='sacct -j 18 --format=JobID,State',stdout="JobID State\n18 COMPLETED\n18.batch FAILED",returned_ns=7),
        "other":dict(command='echo COMPLETED',stdout="COMPLETED",returned_ns=8),
    }
    assert visible_states(calls) == {"17":("PENDING","poll"), "18":("COMPLETED","acct")}


def test_q7_uses_each_views_own_unique_q3_submission():
    from src.ambit.isc_campaign_q3_submissions import project_submitting_calls
    answer = dict(label="resolved",value={"submissions":[{"job":"11"}]},evidence=[{"line":2}])
    partial = dict(answer,label="unknown",value=dict(answer["value"],completeness="unknown"))
    q7 = dict(question="Q7", unit=["11","submission call"],views={})
    units = [dict(question="Q3",unit=["A"],eligible=True,views={"V1":answer,"V4":answer,"AMBIT":partial}),
             dict(question="Q3",unit=["B"],eligible=True,views={"V1":answer}),q7]
    project_submitting_calls(units)
    assert q7["views"]["V4"]["value"] == q7["views"]["AMBIT"]["value"] == "A"
    assert q7["views"]["V1"]["label"] == "unknown"
    assert "V2" not in q7["views"]
