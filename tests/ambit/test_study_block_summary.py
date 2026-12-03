from src.ambit.attributed_analysis import summarize


def test_named_measurements_retain_block_spread_and_exclude_invalid_policy_pairs():
    trials = {}
    values = {}
    for block, count in (("one",2),("two",4),("three",100)):
        for profile in "AD":
            key=f"{block}/{profile}"
            trials[key]=dict(campaign="ensemble-study",block=block,workload="ensemble",controller="agent",
                             group="comparison",interface="frozen",start="forcing",profile=profile,
                             state="closed",science="pass",population="assigned-study",
                             policy_valid=(block!="three" or profile!="D"))
            value=1 if profile=="A" else count
            values[key]={"jobs":dict(subtotal=value,total=value)}
    summary=summarize(trials,values,{"jobs":{}})
    pooled=next(row for row in summary if len(row["blocks"])==3)["deltas"]["A-D"]
    assert pooled["point"] is None
    assert pooled["paired_blocks"] == [
        {"block":"one","point":1.0,"bounds":[1.0,1.0]},
        {"block":"three","point":None,"bounds":[None,None]},
        {"block":"two","point":3.0,"bounds":[3.0,3.0]},
    ]
    assert pooled["complete_blocks"]==2 and pooled["assigned_blocks"]==3
    assert pooled["complete_block_mean"]==2.0


def test_worker_policy_preserves_no_worker_unknown_mismatch_and_verified_states():
    from src.ambit.attributed_operations import worker_policy_fields

    assert worker_policy_fields([])["policy_status"] == "no_workers"
    assert worker_policy_fields([None])["policy_status"] == "unresolved"
    assert worker_policy_fields([True, None])["policy_valid"] is False
    assert worker_policy_fields([None, False])["policy_status"] == "failed_verification"
    assert worker_policy_fields([True, True])["policy_valid"] is True


def test_unknown_policy_on_executed_worker_withholds_only_effect():
    trials = {
        profile: dict(block="one", profile=profile, state="closed", science="pass",
                      population="assigned-study", policy_valid=valid, policy_status=status)
        for profile, valid, status in (("A", True, "verified"), ("B", None, "unresolved"))
    }
    values = {"A": {"jobs": dict(subtotal=1, total=1)}, "B": {"jobs": dict(subtotal=3, total=3)}}
    comparison, = summarize(trials, values, {"jobs": {}})
    assert comparison["deltas"]["A-B"]["point"] is None
    assert comparison["profiles"]["B"]["mean"] == 3
    trials["B"].update(policy_valid=True, policy_status="verified")
    assert summarize(trials, values, {"jobs": {}})[0]["deltas"]["A-B"]["point"] == 2


def test_scheduler_failure_and_partial_start_agree_across_population_reports():
    from src.ambit.attributed_analysis import population_summary
    from src.ambit.study_population import completion

    trials = {p: dict(block="one", profile=p, state="pending", science="unknown",
                      population="assigned-study") for p in "ABCD"}
    trials["A"].update(state="partial", scheduler_states={"14919": "FAILED"})
    values = {p: {"jobs": {"union": ["14919"] if p == "A" else []}} for p in "ABCD"}
    block = population_summary(trials, values)["one"]
    assert (block["assigned"], block["starts"], block["accepted_jobs"], block["failed_jobs"]) == (4, 1, 1, 1)
    assert completion(trials)["A"]["started"] == 1


def test_independent_count_disagreement_withholds_only_affected_measure():
    from src.ambit.attributed_analysis import measure

    trial = {"coverage": {"rank": {"full": True}}, "sources": [],
             "measurement_disagreements": {"opens": {"reason": "independent recount disagrees", "sources": []}}}
    spec = {"coverage": "rank", "stage": "workload", "actors": ["worker"],
            "operation": "open", "outcomes": ["success"], "unit": "occurrence",
            "item": "file", "context": "job"}
    rows = [{"id": "one", "stage": "workload", "actor": "worker", "operation": "open",
             "outcome": "success", "unit": "occurrence", "value": 1, "file": "/f", "job": "1"}]
    disputed = measure(rows, trial, spec, name="opens")
    assert disputed["subtotal"] == 1 and disputed["total"] is None
    assert disputed["coverage"]["reason"] == "independent recount disagrees"
    assert measure(rows, trial, spec, name="unaffected")["total"] == 1
