"""Bounds on the signed difference of witnessed nonnegative counts."""
from docs.ambit.figures.rq1_paper import count_difference_bounds


def test_exact_and_partial_arm_counts():
    assert count_difference_bounds([10, 9], [10, 9], True) == (-1, -1)
    assert count_difference_bounds([10, None], [10, 14], True) == (4, None)
    assert count_difference_bounds([None, 5], [8, 5], True) == (None, -3)
    assert count_difference_bounds([None, None], [10, 25], True) == (None, None)


def test_policy_verification_gate_precedes_arithmetic():
    assert count_difference_bounds([0, 0], [0, 0], False) == (None, None)


def test_published_noaa_bounds_and_gr4j_open_sharing():
    import json
    from pathlib import Path
    import pytest
    from docs.ambit.figures.rq1_paper import cells_for
    from src.ambit.study_rq1 import RECEIVES

    source = Path(__file__).resolve().parents[2] / "output/isc27-rq1-v1/accounting.json"
    if not source.exists():
        pytest.skip("local RQ1 release unavailable")
    data = json.loads(source.read_bytes())
    noaa = cells_for(data, "noaa")
    bounds = []
    for b in range(1, 6):
        cell = noaa[b, "A-D"]
        m = cell["metrics"][RECEIVES]
        bounds.append(count_difference_bounds(m["totals"], m["witnessed"], cell["comparable"]))
    assert bounds == [(0, 0), (3731, None), (3811, 3811), (3966, None), (4186, 4186)]
    gr4j = cells_for(data, "ensemble")
    for b, counts in ((1, [1, 4]), (3, [4, 4]), (5, [4, 1])):
        cell = gr4j[b, "A-D"]
        assert cell["members"]["project → staged"] == ["m1", "m2", "m3", "m4"]
        for side, expected in zip(("source", "destination"), counts):
            events = data["trials"][cell[side]]["metrics"]["forcing_opens"]["entries"]
            assert len({e["id"] for e in events}) == expected
            assert sorted(u for e in events for u in e["units"]) == ["m1","m2","m3","m4"]


def test_every_workflow_and_its_full_matrix_enters_the_paper_figure():
    import json
    from pathlib import Path
    import pytest
    from docs.ambit.figures.rq1_paper import PAPER_PAGES, cells_for, block_trials, heat_display, trajectory_display

    assert list(PAPER_PAGES) == ["noaa", "heat", "trajectory", "ensemble"]
    source = Path(__file__).resolve().parents[2] / "output/isc27-rq1-v1/accounting.json"
    if not source.exists():
        pytest.skip("local RQ1 release unavailable")
    data = json.loads(source.read_bytes())
    for workflow in PAPER_PAGES:
        cells = cells_for(data, workflow)
        arms = [block_trials(data, cells, block) for block in range(1, 6)]
        assert all(set(row) == set("ABCD") for row in arms)
        if workflow == "heat":
            displays = [heat_display(trial) for row in arms for trial in row.values()]
            assert sum(top == "No job" for top, _ in displays) == 10
            assert heat_display(arms[0]["C"])[0] == "12c + 13f"
            assert heat_display(arms[3]["D"])[0] == "0f + 10f"
        if workflow == "trajectory":
            counts = [trajectory_display(trial) for row in arms for trial in row.values()]
            assert counts.count(("1 / 1 / 1", "3 jobs")) == 2
            assert counts.count(("1 / 1 / 0", "2 jobs")) == 18
