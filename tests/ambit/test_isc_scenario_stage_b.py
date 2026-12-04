from src.ambit.isc_scenario_stage_b import inventory, score, s1_preparation_units, s2_declared_origin


def test_declared_values_are_scored_against_independent_truth():
    assert score("archive", "staged", "declared") == "wrong"
    assert score("staged", "staged", "resolved") == "correct"
    assert score("staged", None, "unknown") == "unknown"
    assert score(True, None, "not_applicable") == "not_applicable"


def test_q2_counts_only_preparation_actions_and_passing_jobs():
    copies = {"inputs": [{"date": "2023-05-01"}, {"date": "2023-05-07"}]}
    assert s1_preparation_units({"preparation": copies, "scientific_verdict": {"scientific_result": "pass"}}) == [
        "2023-05-01", "2023-05-07"
    ]
    assert s1_preparation_units({"preparation": copies, "scientific_verdict": {"scientific_result": "fail"}}) == []


def test_q5_inventory_counts_only_witnessed_native_record_ids():
    path = {"file": "archive", "member": "fs", "record": 8}
    good = {"kind": "worker_open", "outcome": "success", "evidence": path}
    projected = {"kind": "worker_open", "path": "/input", "evidence": path}
    failed = {"kind": "worker_open", "outcome": "failed", "evidence": dict(path, record=9)}
    dns = {"kind": "worker_dns", "evidence": dict(path, member="dns", record=1)}
    result = inventory([projected, projected], [good, failed, dns])
    assert result["total"] == 1
    assert result["counts"]["successful file open"] == 1
    assert result["counts"]["failed file open"] == 0
    assert result["counts"]["DNS"] == 0
    assert result["share_of_ambit_witnessed"] == {"numerator": 1, "denominator": 3}


def test_path_text_reports_a_declaration_and_preserves_a_strict_reading():
    main, strict = s2_declared_origin()
    assert main == {"label": "declared", "value": "current"}
    assert strict == {"label": "unknown", "value": None}
