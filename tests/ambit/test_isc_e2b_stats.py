import pytest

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
