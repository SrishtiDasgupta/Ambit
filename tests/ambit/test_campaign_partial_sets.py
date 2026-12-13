from src.ambit.isc_campaign_v4_analysis import score
from src.ambit.isc_campaign_q3_submissions import incomplete_submissions


def test_guarded_print_16877_is_unknown_only_for_compatible_launchers():
    job = "16877"
    ref = {"file": "scheduler/16877.scontrol"}
    snapshots = {job: [({"uid": 39200065, "host": "login", "alloc_sid": 2246245}, ref)]}
    launch = dict(operation="exec", filename="/usr/bin/sbatch", host="login", uid=39200065,
                  sid=2246245, executor_calls=["A"], evidence={"ordinal": 113})
    answer = dict(label="resolved", value={"submissions": [{"job": "17"}], "login_execs": ["sbatch"]},
                  evidence=[{"line": 1}])
    units = [dict(question="Q3", unit=[c], eligible=True, views={"AMBIT": dict(answer)}) for c in "AB"]
    from src.ambit.isc_campaign_witnesses import attach_witnesses

    def witness():
        attach_witnesses(units, {}, {job: ("A", [ref])}, {}, {}, {})

    witness()
    assert next(r for r in score(units)["rows"] if r["view"] == "AMBIT")["outcome"] == "wrong"
    incomplete_submissions(units, [{"job": job, "evidence": [ref]}], snapshots, {},
                           [launch, dict(launch, sid=7, executor_calls=["B"])])
    witness()
    rows = [r for r in score(units)["rows"] if r["view"] == "AMBIT"]
    assert rows[0]["outcome"] == "unknown"
    assert rows[0]["value"]["submissions"] == [{"job": "17"}]
    assert rows[0]["value"]["possible_jobs"] == [job]
    assert rows[1]["outcome"] == "resolved"


def test_mixed_job_membership_preserves_proven_counts_and_input_objects():
    from src.ambit.isc_campaign_public_inputs import question_units
    from src.ambit.isc_campaign_public_operations import public_operation_units
    from .test_campaign_public_operations import event

    placed = event(1, boot="b", pid=7, birth=5, at=10)
    unplaced = dict(placed, tree=None, evidence={"ordinal": 2})
    inputs = {"x": {placed["path"]: "project"}}
    units = question_units("17", inputs, [placed, unplaced], [], {}, all_processes=True)
    partial = units[0]["views"]["AMBIT"]
    assert partial["label"] == "unknown"
    assert len(partial["value"]["objects"]) == 1
    assert partial["value"]["completeness"] == "unknown"
    assert {"ordinal": 2} in partial["evidence"]
    units = public_operation_units({"job": "17"}, [placed, unplaced], inputs, "/project", "",
                                   None, [], [], all_processes=True)
    count, = [u["views"]["AMBIT"] for u in units if u["question"] == "Q5"]
    assert count["label"] == "unknown"
    assert count["value"]["raw"] == 1
    assert count["value"]["completeness"] == "unknown"
