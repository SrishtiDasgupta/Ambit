"""Accounting and evidence boundaries for the matched RQ1 comparison."""
import pytest

from src.ambit.study_rq1 import partition, label, receive_complete, compare_amounts


def test_shared_open_and_cross_transition_union():
    groups = {"a": "project → staged", "b": "project → staged", "c": "staged → staged"}
    entries = [
        {"id": "same-open", "value": 1, "units": ["a", "b"], "basis": "science"},
        {"id": "other-open", "value": 1, "units": ["a", "c"], "basis": "science"},
        {"id": "unbound", "value": 1, "units": [], "basis": "worker, unit unresolved"},
    ]
    assert partition(entries, groups) == {
        "science · project → staged": 1, "science · shared across transitions": 1,
        "worker, unit unresolved": 1,
    }
    with pytest.raises(ValueError, match="duplicate"):
        partition(entries + entries[:1], groups)
    with pytest.raises(ValueError, match="unit"):
        partition(entries, {})


def test_failed_or_missing_or_inapplicable_is_not_a_retained_role():
    assert label({"roles": [], "state": "failed", "role_complete": False}, True) == "failed"
    assert label({"roles": [], "state": "unexecuted", "role_complete": False}, True) == "unexecuted"
    assert label({"roles": ["project"], "state": "verified", "role_complete": False}, True) == "unresolved (observed project)"
    assert label({"roles": [], "state": "verified", "role_complete": False}, False) == "inapplicable"


def test_exact_socket_count_can_coexist_with_incomplete_receive_count():
    rank = {"value": 1, "stage_entry": "verified", "source_coverage": {"transfer": "partial", "connect": "complete"}}
    assert not receive_complete(rank)
    assert receive_complete(dict(rank, value=0, stage_entry="unknown"))


def test_unknown_and_unsigned_remain_distinct_from_exact_zero():
    assert compare_amounts(0, 0, True) == 0
    assert compare_amounts(None, 0, True) is None
    assert compare_amounts(4, 8, False) is None


def test_released_population_and_independent_worked_comparisons():
    from pathlib import Path
    from src.ambit.study_rq1 import build, INPUTS, SOCKETS, RECEIVES, ITERATIONS
    from src.ambit.study_rq1_report import render

    root = Path(__file__).resolve().parents[2]
    if not all((root / p).is_file() for p, _ in INPUTS.values()):
        pytest.skip("sealed study releases are local artifacts")
    data = build(root)
    cells = {(c["block"], c["pair"]): c for c in data["comparisons"]}
    assert len(data["trials"]) == len(cells) == 80
    assert sum(len(units) for c in cells.values() for units in c["members"].values()) == 320
    noaa = cells["noaa-05", "A-D"]
    assert noaa["metrics"][RECEIVES]["rows"] == {
        "scientific use · acquire → acquire": [1341, 1245], "scientific use · project-open → acquire": [0, 4282]}
    assert noaa["metrics"][RECEIVES]["delta"] == 4186
    assert cells["noaa-02", "A-D"]["metrics"][SOCKETS]["delta"] == 6
    assert cells["noaa-02", "A-D"]["metrics"][RECEIVES]["delta"] is None
    assert cells["noaa-02", "D-C"]["metrics"][SOCKETS]["totals"] == [8, 10]
    assert cells["noaa-02", "D-C"]["metrics"][SOCKETS]["delta"] is None
    assert cells["heat-04", "A-D"]["metrics"][ITERATIONS]["totals"] == [10, 10]
    assert cells["trajectory-04", "A-D"]["metrics"]["trajectory_attempts"]["rows"][
        "failed attempt in recorded job · read → read"] == [1, 0]
    assert cells["ensemble-03", "A-D"]["metrics"]["forcing_opens"]["rows"] == {
        "scientific use · project → staged": [4, 4]}
    sockets = [e for t in data["trials"].values() if t["workflow"] == "noaa" for e in t["metrics"][SOCKETS]["entries"]]
    assert sum(bool(e["units"]) for e in sockets) == 40
    assert sum(e["transfer_peer_ports"] == [18382] and not e["units"] for e in sockets) == 49
    assert sum(len(e["units"]) == 4 for t in data["trials"].values() if t["workflow"] == "ensemble"
               for e in t["metrics"]["forcing_opens"]["entries"]) == 5
    html = render(data)
    for block, pair in cells:
        assert html.count(f'<article id="{block}-{pair}">') == 1
        assert f'href="#{block}-{pair}"' in html
