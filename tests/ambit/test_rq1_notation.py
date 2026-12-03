"""Ensure the notation view distinguishes scientific route sets from failed or unobserved work."""
import json
from pathlib import Path

import pytest

from docs.ambit.figures.rq1_notation import route_sets, quantity, render


def test_route_intersection_uses_independent_arm_membership():
    def verified(role):
        return dict(role_complete=True, roles=[role], state="verified")
    trials = [
        {"m1": verified("project"), "m2": verified("project"), "m3": verified("staged")},
        {"m1": verified("staged"), "m2": dict(role_complete=False, roles=[], state="failed"), "m3": verified("staged")},
    ]
    cell = {"members": {"project → staged": ["m1"], "project → failed": ["m2"], "staged → staged": ["m3"]},
            "classification": {"project → staged": "changed", "project → failed": "failed, unexecuted or unresolved",
                               "staged → staged": "retained"}}
    left, right, matches = route_sets(cell, trials)
    assert left["project"] == {"m1","m2"}
    assert right["staged"] == {"m1","m3"}
    assert matches["project → staged"] == {"m1"}
    assert "project → failed" not in matches
    cell["members"]["project → staged"] = ["m1","m2"]
    with pytest.raises(ValueError):
        route_sets(cell, trials)


def test_partial_zero_and_exact_zero_are_distinct():
    assert quantity(0,0) == "0"
    assert "unknown" in quantity(None,0)
    assert "witnessed" in quantity(None,0)


def test_campaign_notation_maps_every_released_comparison():
    from src.ambit.study_rq1 import METRICS
    root = Path(__file__).resolve().parents[2]
    path = root / "output/isc27-rq1-v1/accounting.json"
    if not path.is_file():
        pytest.skip("local RQ1 release unavailable")
    data = json.loads(path.read_bytes())
    html = render(data, "example")
    for c in data["comparisons"]:
        slug = f"{c['block']}-{c['pair']}"
        assert html.count(f'id="{slug}"') == 1
        for name in METRICS[c["workflow"]]:
            assert html.count(f'id="{slug}-{name}"') == 1
    assert "5,527 − 1,341 = +4,186" in html
