from src.ambit.isc_campaign_public_operations import public_operation_units


def event(number, **fields):
    row = dict(job="17", rank=None, host="node1", operation="open", path="/project/inputs/x",
               success=True, read=True, errno=0, application=False, evidence={"ordinal": number},
               tree={"step": "1", "evidence": [{"ordinal": 99}]})
    return {**row, **fields}


def units(rows, accounting="", owners=(), creator=None):
    return {(r["question"], *r["unit"]): r["views"] for r in public_operation_units(
        {"job": "17", "failed": True}, rows, {"x": {"/project/inputs/x": "project"}},
        "/project", accounting, "17.psv", owners, creator)}


def test_visibility_union_and_raw_distinct_failed_counts():
    result = units([event(1), event(2, application=True), event(3, success=False, errno=2),
                    event(4, tree=None), event(5, job="18")])
    views = result["Q5", "17", "project input"]
    assert views["AMBIT"]["value"] == dict(raw=3, distinct=2, failed_raw=1, failed_distinct=1,
                                           unnamed_raw=0)
    assert views["V4"]["value"]["raw"] == views["V2"]["value"]["distinct"] == 1
    assert views["V4"]["evidence"] == [{"ordinal": 2}]
    assert "V1" not in views and "V3" not in views
    assert result["Q7", "17", "input open", "x"] == {}  # No Q1 source in this unit test.
    failures = result["Q7", "17", "observed failures"]
    assert set(failures) == {"AMBIT"}
    assert failures["AMBIT"]["value"][0]["errno"] == 2


def test_exact_failed_step_and_unique_submission_credit():
    def acct(step, state, code):
        return "|".join([step, state, code] + [""] * 8)
    data = "\n".join([acct("17", "FAILED", "16:0"), acct("17.3", "FAILED", "16:0"),
                      acct("17.extern", "COMPLETED", "0:0"), acct("170.1", "FAILED", "2:0")])
    result = units([], data, ["call"], {"file": "e1"})
    step = result["Q7", "17", "failed steps"]
    assert set(step) == {"V2", "V4", "AMBIT"}
    assert step["V2"]["value"] == [{"step": "3", "state": "FAILED", "exit_code": "16:0"}]
    assert step["V2"]["evidence"] == [{"file": "17.psv", "line": 2}]
    assert result["Q7", "17", "input open", "x"] == {}
    assert result["Q7", "17", "submission call"]["AMBIT"]["value"] == "call"
    for owners, creator in [([], {}), (["a", "b"], {"file": "e1"}), (["a"], None)]:
        assert units([], "", owners, creator)["Q7", "17", "submission call"] == {}


def test_observed_empty_and_unsupported_are_distinct():
    psv = "|".join(["17.batch", "COMPLETED", "0:0"] + [""] * 8)
    result = units([event(1, application=True), event(2, path="/etc/passwd")], psv)
    assert result["Q7", "17", "failed steps"]["AMBIT"]["value"] == []
    assert result["Q7", "17", "observed failures"]["AMBIT"]["value"] == []
    assert "V4" not in result["Q7", "17", "observed failures"]
    counts = result["Q5", "17", "other file"]["V4"]["value"]
    assert counts["raw"] == counts["distinct"] == 0
    assert counts["failed_raw"] is counts["failed_distinct"] is None
    assert units([], "not a sacct row")["Q7", "17", "failed steps"] == {}


def test_normal_unit_builder_exposes_category_counts_and_failed_step(tmp_path):
    import hashlib
    import json
    from pathlib import Path
    from src.ambit.isc_campaign_v4_normalize import make_units
    from src.ambit.isc_campaign_v4_analysis import score

    readme = Path("review/isc27_v4/stage_campaign/option_b/projects/lammps/README.md")
    (tmp_path / "project.json").write_text(json.dumps(
        dict(flow="lammps", project="/project", readme=hashlib.sha256(readme.read_bytes()).hexdigest())))
    (tmp_path / "17.psv").write_text("|".join(["17.batch", "FAILED", "16:0"] + [""] * 8))
    manifest = dict(files={"project.json": {}, "17.psv": {}}, jobs={"17": {"sacct": "17.psv"}})
    job = dict(job="17", failed=True, evidence=[], hosts=["node1"], science=None)
    row = event(1, step=None, boot="boot", pid=42, birth=10, host_path="/project/inputs/x", at=11, id="open-1")
    rows = score(make_units(tmp_path, manifest, {}, [job], [row], [], {}, {}))["rows"]
    assert any(r["unit"] == ["17", "other project path"] and r["view"] == "AMBIT"
               and r["value"]["distinct"] == 1 for r in rows)
    assert any(r["unit"] == ["17", "failed steps"] and r["view"] == "V4"
               and r["value"][0]["exit_code"] == "16:0" for r in rows)


def test_report_summary_requires_one_admitted_and_credited_e1():
    from src.ambit.isc_campaign_public_operations import public_job_summaries
    row = dict(question="Q5", unit=["17", "inventory"], view="V3", label="unknown", value=None)
    binding = dict(job="17", status="unique", evidence={"ordinal": 8}, scheduler={"file": "snap"},
                   credited_calls=["c"])
    report = public_job_summaries([row], [binding])["17"]
    assert report["submission_call"]["call"] == "c"
    assert report["views"]["V3"]["Q5"]["inventory"] == {"label": "unknown", "value": None}
    for bindings in [[binding, binding], [dict(binding, credited_calls=[])], [dict(binding, status="unresolved")]]:
        assert public_job_summaries([row], bindings)["17"]["submission_call"] is None


def test_job_level_key_and_returned_evidence_for_completed_job():
    rows = [event(1), event(2, tree=dict(step="batch", evidence=[{"ordinal": 10}])),
            event(3, tree=dict(step="2", rank=4, evidence=[{"ordinal": 11}]))]
    text = "srun: error: node1: tasks 0-3: Exited with exit code 16"
    calls = {key: dict(command=cmd, stdout=text) for key, cmd in
             enumerate(["cat slurm-17.err", "cat slurm-18.err", "echo cat slurm-17.err"])}
    result = public_operation_units(dict(job="17", failed=False), rows, {}, "/project", "", None, [], None,
                                    calls=calls, call_sources={k: {"group": k} for k in calls})
    views = {tuple(r["unit"]): r["views"] for r in result}
    counts = views["17", "other project path"]["AMBIT"]["value"]
    assert (counts["raw"], counts["distinct"]) == (3, 1)
    returned = views["17", "returned task exits"]
    assert set(returned) == {"V1", "V4", "AMBIT"}
    assert returned["V1"]["value"] == [dict(host="node1", tasks="0-3", exit_code=16)]
    assert [r["group"] for r in returned["V4"]["evidence"]] == [0]
    assert views["17", "failed steps"] == {}


def test_all_retained_socket_kinds_contribute_to_resource_counts_and_failure_facts():
    from src.ambit.schemas.network_sensor_records import NetworkOperation

    rows = []
    for kind in NetworkOperation:
        rows.extend([event(len(rows), operation=kind.value, address="127.0.0.1", port=8080, transport="tcp"),
                     event(len(rows) + 1, operation=kind.value, address=None, success=False, errno=9)])
    rows.extend([event(50, operation="exec", path="/usr/bin/lmp"), event(51, path="/usr/bin/lmp")])
    result = units(rows)
    for kind in NetworkOperation:
        views = result["Q5", "17", "socket " + kind.value]
        assert set(views) == {"AMBIT"}
        assert views["AMBIT"]["value"] == dict(raw=2, distinct=1, failed_raw=1, failed_distinct=0,
                                                unnamed_raw=1)
    failures = result["Q7", "17", "observed failures"]["AMBIT"]["value"]
    assert {(fact["operation"], fact["errno"]) for fact in failures} == {(k.value, 9) for k in NetworkOperation}
    assert result["Q5", "17", "executable or wrapper path"]["AMBIT"]["value"]["raw"] == 1
    assert sum(v["AMBIT"]["value"]["raw"] for key, v in result.items() if key[0] == "Q5") == len(rows) - 1


def test_q7_uses_same_job_q1_witnesses_including_aliases_but_never_only_a_declaration():
    row = event(1, path="/alias")
    ref = row["evidence"]
    obj = {"objects": [{"path": "/alias", "declared_paths": ["/declared"], "alias": True}]}
    declared = dict(label="declared", value={"paths": ["/declared"]}, evidence=[{"group": 4}])
    resolved = dict(label="resolved", value=obj, evidence=[ref, ref, {"file": "input-objects.json"}])
    q1 = [dict(question="Q1", unit=["17", "x"], views={"AMBIT": resolved, "V4": declared, "V1": declared}),
          dict(question="Q1", unit=["18", "x"], views={"V2": resolved}),
          dict(question="Q1", unit=["17", "y"], views={})]
    result = public_operation_units(dict(job="17"), [row], {"x": {"/declared": "project"}, "y": {}},
                                    None, "", None, [], None, q1_units=q1)
    answers = {r["unit"][-1]: r["views"] for r in result if r["unit"][1] == "input open"}
    assert set(answers["x"]) == {"AMBIT"}
    assert answers["x"]["AMBIT"]["value"] == dict(observed_read_openat=1, actual_read="unknown", **obj)
    assert answers["y"]["AMBIT"]["value"] == dict(observed_read_openat=0, actual_read="unknown")


def test_missing_worker_tree_scores_unknown_for_relevant_inventory_and_failure():
    from src.ambit.isc_campaign_v4_analysis import score
    rows = [event(1), event(2, tree=None), event(3, operation="connect", address="127.0.0.1",
                                                success=False, errno=111, tree=None)]
    questions = public_operation_units({"job": "17"}, rows, {}, "/project", "", None, [], [],
                                       all_processes=True)
    scored = {(r["question"], *r["unit"], r["view"]): r for r in score(questions)["rows"]}
    for key, ordinal in [(("Q5", "17", "other project path", "AMBIT"), 2),
                         (("Q5", "17", "socket connect", "AMBIT"), 3),
                         (("Q7", "17", "observed failures", "AMBIT"), 3)]:
        assert scored[key]["outcome"] == "unknown"
        assert {"ordinal": ordinal} in scored[key]["evidence"]


def test_normalized_unplaced_socket_has_no_owner_and_is_scored_once(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from src.ambit import isc_campaign_v4_normalize as normalizer
    from src.ambit.isc_campaign_v4_analysis import score

    job = dict(job="17", hosts=["node1"], failed=False, evidence=[])
    replay = SimpleNamespace(health={"success": {"status": "clean"}}, members={"capture-terminal.json": b"{}"})
    row = event(8, id="s8", boot="b", step=None, tree=None, operation="connect", address="127.0.0.1",
                path=None, pid=88, at=10, executor_calls=[])
    monkeypatch.setattr(normalizer, "call_inventory", lambda *a, **kw: ({}, [], None))
    monkeypatch.setattr(normalizer, "scheduler_inventory", lambda *a: ([job], {"17": []}))
    monkeypatch.setattr(normalizer, "read_transport", lambda *a, **kw: replay)
    monkeypatch.setattr(normalizer, "read_operations", lambda *a: ([row], [], []))
    manifest = dict(files={}, jobs={"17": {}}, unmatched=[],
                    archives=[dict(job="17", host="node1", path="native.tgz", sha256="test")])
    result = normalizer.normalize(tmp_path, manifest)
    public, = result["operations"]
    assert (public["capture_job"], public["job"], public["call"], public["attribution"]) == (
        "17", None, None, "unresolved")
    unit, = [r for r in score(result["question_units"])["rows"] if r["view"] == "AMBIT"
             and r["question"] == "Q5" and r["unit"] == ["17", "socket connect"]]
    assert unit["outcome"] == "unknown" and unit["evidence"] == [{"ordinal": 8}]
