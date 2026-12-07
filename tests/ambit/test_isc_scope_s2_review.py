import json

from src.ambit.isc_scope_s2_review import LOGIN, NODES, review


def test_missing_stale_rank_stops_with_a_retained_scientific_failure(tmp_path):
    slot = "s2-01"
    for host in (LOGIN, *NODES):
        path = tmp_path / f"s2-{slot}-result-{host}.json"
        path.write_text(json.dumps({"rc": 0, "stdout": "{}"}))
    ordinary = tmp_path / "s2-ordinary" / slot
    ordinary.mkdir(parents=True)
    trial = {"stale_node": NODES[0], "placement": [{"host": NODES[1], "member": "m2"}],
             "science": {"passed": False, "reason": "missing member results"}}
    (ordinary / "controller-result.json").write_text(json.dumps({"cases": [trial]}))
    result = review(tmp_path, slot)
    assert not result["qualified"]
    assert result["answers"] == []
    assert result["scientific_failure"] == trial
    assert result["missing_member_hosts"] == [NODES[0], *NODES[2:]]
