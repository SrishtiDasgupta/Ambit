def synthetic(*, terminal=True, ambiguous=False):
    visits = [dict(id="visit", trigger_job="1", trigger="failed", trigger_sequence=1,
                   outstanding=["histogram"], feedback_request={"source": "request"}, next_accept={"jobs":["2"]})]
    attempts = {
        f"job:{n}": dict(id=f"job:{n}", level="job", job=str(n), sequence=seq, units=[unit],
                         sources=[{"source": f"job-{n}"}], state=state, call=f"call-{n}")
        for n, seq, unit, state in ((1,1,"histogram","failed"), (2,2,"trajectory","success"),
                                    (3,3,"other","success"), (4,4,"histogram","success"))}
    events = {
        key: dict(id=key, job=str(n), call=f"call-{n}", stage="workload", actor="worker", operation="open",
                  outcome="success", unit="occurrence", value=1, item=unit, sources=[{"source": key}])
        for key, n, unit in (("write", 2, "trajectory"), ("unrelated", 3, "other"), ("read", 4, "histogram"))}
    links = [dict(kind="job-operation", origin=f"job:{e['job']}", consumer=key, sources=e["sources"])
             for key, e in events.items()]
    links.append(dict(kind="produces-trajectory-used-by", origin="write", consumer="read", sources=[{"source":"identity"}]))
    retries = [dict(level="job", unit="histogram", state="unresolved" if ambiguous else "confirmed",
                    prior=None if ambiguous else "job:1", next="job:4", candidates=["job:1"], sources=[{"source":"feedback"}])]
    unit = dict(verified_attempt_ids=["job:4"] if terminal else [], sources=[{"source":"scientific-check"}])
    assignment = dict(workflow="trajectory", units={"histogram":unit}, transcript={"closed":True},
                      submissions={"unresolved":False, "closed_zero":False})
    return visits[0], assignment, attempts, retries, links, events


def test_nonadjacent_retry_includes_linked_producer_excludes_independent_job():
    from src.ambit.study_obligation_propagation import follow

    visit, assignment, attempts, retries, links, events = synthetic()
    row = follow(visit, "histogram", assignment, attempts, retries, links, events)
    assert row["stop"]["state"] == "verified"
    assert row["retry_attempts"] == ["job:4"]
    assert row["prerequisite_jobs"] == ["2"]
    assert row["work"]["event_ids"] == ["read", "write"]
    assert "unrelated" not in row["work"]["event_ids"]


def test_missing_feedback_join_remains_unresolved_at_closed_boundary():
    from src.ambit.study_obligation_propagation import follow

    visit, assignment, attempts, retries, links, events = synthetic(ambiguous=True)
    row = follow(visit, "histogram", assignment, attempts, retries, links, events)
    assert row["stop"]["state"] == "unresolved"
    assert not row["work"]["event_ids"]


def test_zero_job_closure_and_union_keep_distinct_denominators():
    from src.ambit.study_obligation_propagation import follow, scope_union

    visit, assignment, attempts, retries, links, events = synthetic()
    trial = dict(assignment, submissions={"unresolved":False,"closed_zero":True})
    visit = dict(visit, trigger_job=None, trigger="refused", outstanding=["histogram"])
    attempts = {"submission:refused": dict(id="submission:refused", level="submission", sequence=1,
                units=["histogram"], sources=[{"source":"request"}], state="refused", call="refused")}
    row = follow(visit, "histogram", trial, attempts, [], [], {})
    assert row["stop"]["state"] == "closed" and row["work"]["worker_exact_zero"]
    assert scope_union({"a":["read"],"b":["read","write"]}, events)["shared_event_ids"] == ["read"]
    assert scope_union({}, events)["event_ids"] == []


def test_data_use_withheld_leaves_retry_and_excludes_prerequisite_scope():
    from src.ambit.study_obligation_propagation import follow

    visit, assignment, attempts, retries, links, events = synthetic()
    linked = [link for link in links if link["kind"] != "produces-trajectory-used-by"]
    row = follow(visit, "histogram", assignment, attempts, retries, linked, events)
    assert row["stop"]["state"] == "verified"
    assert row["prerequisite_jobs"] == []
    assert row["work"]["event_ids"] == ["read"]


def test_incomplete_arm_withholds_signed_value_and_zero_is_a_valid_contrast():
    from src.ambit.study_obligation_propagation import exact_signed

    row = dict(signed_value_exact=True, comparable=True, signed_value=0,
               source_value={"total": 0}, destination_value={"total": 0})
    assert exact_signed(row) == 0
    assert exact_signed(dict(row, destination_value={"total":None, "subtotal":0})) is None
    assert exact_signed(dict(row, comparable=False)) is None


def test_sealed_obligation_examples_and_population(tmp_path):
    import json
    from pathlib import Path

    import pytest

    from src.ambit.study_obligation_propagation import build

    if not Path("temp/isc-operator-questions-3b-verified/receipt.json").is_file():
        pytest.skip("requires the verified study edition")
    target = tmp_path / "study"
    counts = build(target)
    assert counts["assignments"] == counts["contrasts"] == 80
    assert counts["transitions"] == 320
    table = json.loads((target / "figure-data.json").read_bytes())
    branches = json.loads((target / "branches.json").read_bytes())
    examples = table["examples"]
    noaa = [r for r in examples if r["workflow"] == "noaa"]
    assert [r["next_accept"]["intervening_dispatches"] for r in noaa] == [1, 2, 1]
    assert [r["next_job_coverage"]["total"] for r in noaa] == [0, 8, 8]
    assert [[w["port"] for item in r["dated_proxy"] for w in item["endpoints"]] for r in noaa] == [[], [18380], [18380]]
    heat, trajectory, ensemble = examples[3:]
    assert heat["trigger"]["job"] == "15000" and heat["jobs"] == ["15001"]
    assert len(heat["dependency_edges"]) == 8 and len(heat["work"]["prior_inputs"]) == 1
    assert trajectory["trigger"]["job"] == "15078" and trajectory["jobs"] == ["15080"]
    assert trajectory["next_accept"]["jobs"] == trajectory["prerequisite_jobs"] == ["15079"]
    assert ensemble["jobs"] == ["15143"] and len(ensemble["forcing_member_links"]) == 4
    open_id, = {edge["origin"] for edge in ensemble["forcing_member_links"]}
    assert open_id in branches["unions"][ensemble["trial"]]["shared_event_ids"]
    assert len(branches["unions"][ensemble["trial"]]["owners"][open_id]) == 4
    assert sum(r["submissions"]["closed_zero"] for r in table["trials"].values()) == 15
    cells = {(r["block"], r["pair"]): r for r in table["contrasts"]}
    assert cells["noaa-02", "D-C"]["displayed_point"] is None
    assert cells["noaa-02", "D-C"]["destination_value"]["total"] == 10
    assert sum(r["stable_role"] for r in table["transitions"] if r["workflow"] == "trajectory") == 40
    baseline = Path("temp/isc-propagation-corrected-v2-a/result/response_panel.json")
    assert baseline.read_bytes() == (target / "next-accepted-panel-v1.json").read_bytes()


def test_missing_lifetime_cannot_create_a_process_or_complete_object_identity():
    from src.ambit.study_obligation_propagation import event_breadth

    backing = dict(verified_backing=True, inode=12, mount_id=4, mount_namespace_inode=3, device=[0, 5])
    row = dict(id="open", job="1", step="1.0", rank=0, operation="open", target=backing,
               process=dict(host="node", pid=44))
    complete = dict(row, id="known", process=dict(host="node", boot_id="boot", pid=44, start_ticks=20))
    breadth = event_breadth(["open", "known"], {"open":row,"known":complete})
    assert breadth["job_step_ranks"] == [("1", "0", 0)]
    assert len(breadth["process_lifetimes"]) == 1
    assert breadth["incomplete_object_scope"] == ["open"]


def test_branch_union_preserves_native_amount_without_allocating_shared_bytes_twice():
    from src.ambit.study_obligation_propagation import scope_union

    copy = dict(stage="preparation", actor="login", operation="copy", outcome="success", unit="bytes", value=15)
    data = scope_union({"a":["copy","copy"], "b":["copy"]}, {"copy":copy})
    assert data["stage_resource"][0]["witnessed_amount"] == 15
    assert data["owners"]["copy"] == ["a", "b"]


def test_matched_situation_requires_issuer_visible_preparation_replies():
    from src.ambit.study_obligation_propagation import visit_situation

    situation = "application-refusal-all-inputs-prepared"
    visit = dict(situation=situation, staged_before=["first", "second"], preparation_replies_visible=["first"])
    assert visit_situation(visit, ["first", "second"]) == "application-refusal-preparation-visibility-unresolved"
    visit["preparation_replies_visible"].append("second")
    assert visit_situation(visit, ["first", "second"]) == situation
