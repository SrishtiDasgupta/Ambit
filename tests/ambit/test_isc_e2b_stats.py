import pytest

from src.ambit.isc_e2b_publish import noaa_host_blocks
from src.ambit.isc_e2b_stats import band_label, block_deltas, calibrate, inference


def test_block_and_one_sided_bound_keep_distinct_confidence_limits() -> None:
    pytest.importorskip("scipy.stats")
    row = block_deltas((100.0, 105.0, 210.0, 200.0))
    assert row["mean_percent"] == pytest.approx(5)
    result = inference([-1, 0, 1])
    assert result["estimate_percent"] == 0
    assert result["two_sided_ci95_percent"] == pytest.approx([-2.4841, 2.4841], rel=1e-4)
    assert result["upper95_percent"] == pytest.approx(1.6859, rel=1e-4)
    assert result["equivalence"] == "equivalent"
    assert inference([1])["equivalence"] == "inconclusive"


def test_band_thresholds_exclude_on_arms_and_keep_unavailable() -> None:
    def arm(mode, samples):
        result = dict(median_samples_ns=samples)
        return dict(kind="pilot", mode=mode, hosts={"node1": dict(before=result, after=result)})
    thresholds = calibrate([arm("off", [300] * 5), arm("default", [1000] * 5)])["node1"]
    assert thresholds["off_median_ns"] == 300
    assert band_label(300, thresholds) == "fast"
    assert band_label(400, thresholds) == "slow"
    assert band_label(None, thresholds) == "unavailable"


def test_noaa_host_block_uses_slowest_rank_and_requires_same_rank_placement():
    slots = ["a1", "b1", "b2", "a2"]
    timings = {
        slot: {"ranks": [{"rank": 0, "host": "node1", "body_ns": 70},
                         {"rank": 1, "host": "node1", "body_ns": ns}]}
        for slot, ns in zip(slots, (100, 110, 132, 120))
    }
    block = dict(route="noaa", kind="comparison", block=1, slots=slots, incomplete=[])
    row, = noaa_host_blocks([block], timings)
    assert row["host_body_ns"] == [100, 110, 132, 120]
    assert abs(row["mean_percent"] - 10) < 1e-10
    timings["b1"]["ranks"][0]["rank"] = 2
    row, = noaa_host_blocks([block], timings)
    assert "mean_percent" not in row
