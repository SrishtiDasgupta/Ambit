from copy import deepcopy

import pytest

from src.ambit.isc_e3_open import ASSIGNMENTS, operator, schedule
from src.ambit.isc_e3_open_site import RATE, summarize_workers


def test_open_rate_schedule_has_all_opposite_order_pairs():
    original = operator.load(ASSIGNMENTS)["e3_open_rate"]
    plan = schedule(original, {})
    assert len({spec["slot"] for spec in plan}) == 16
    assert {spec["nodes"] for spec in plan} == {1, 2, 4, 8}
    assert all(len(spec["e3_nodes"]) == spec["nodes"] for spec in plan)
    assert all(spec["ranks_per_node"] == 1 for spec in plan)
    with pytest.raises(ValueError):
        schedule(original[:-1], {})


@pytest.fixture
def witness():
    return dict(job="42", host="node1", rank=0, step=0, release_realtime_ns=6_000_000_000,
                fixture_sha256="pin", clock_sample=[1_000_000_000, 2_000_000_000, 1_000_000_010],
                clock_state=0, clock_max_error_us=1_000, start_boottime_ns=5_000_000_000,
                clock_reference="node1",
                clock_round_trips=[[4_000_000_000, 4_000_000_000, 4_000_000_000],
                                   [35_001_000_000, 35_001_000_000, 35_001_000_000]],
                bins=[dict(start_ns=5_000_000_000 + i * 100_000_000,
                           end_ns=5_000_000_000 + (i + 1) * 100_000_000,
                           present=3_200, missing=3_200) for i in range(300)])


def test_open_rate_reconciles_host_local_windows_and_bounds_overlap(witness):
    second = deepcopy(witness)
    second.update(host="node2", rank=1)
    rows = dict(node1=witness, node2=second)
    hashes = dict(node1="pin", node2="pin")
    result = summarize_workers(rows, tuple(rows), "42", 6_000_000_000, hashes)
    assert result["passed"]
    assert result["by_host"]["node2"]["opens_per_second"] == RATE
    assert 29.8 < result["common_seconds_lower_bound"] < 30
    for sample in second["clock_round_trips"]:
        sample[1] += 500_000_000
    result = summarize_workers(rows, tuple(rows), "42", 6_000_000_000, hashes)
    assert not result["passed"]


def test_open_rate_does_not_confuse_low_offered_load_with_observer_loss(witness):
    for sample in witness["bins"]:
        sample.update(present=100, missing=100)
    result = summarize_workers({"node1": witness}, ("node1",), "42",
                               6_000_000_000, {"node1": "pin"})
    assert result["by_host"]["node1"]["opens_per_second"] == 2000
    assert not result["passed"]
    witness["clock_state"] = 5
    with pytest.raises(ValueError, match="realtime discipline"):
        summarize_workers({"node1": witness}, ("node1",), "42",
                          6_000_000_000, {"node1": "pin"})
