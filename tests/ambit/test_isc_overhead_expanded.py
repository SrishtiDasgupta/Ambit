from src.ambit.isc_overhead_expanded import compare


def test_expanded_schedules_keep_both_signed_pair_estimates_and_missing_pairs():
    design = {"routes": [{"route": "fixed", "arms": [
        {"id": "a", "pair": 1, "order": 1, "mode": "ON"},
        {"id": "b", "pair": 1, "order": 2, "mode": "OFF"},
        {"id": "c", "pair": 2, "order": 1, "mode": "OFF"},
        {"id": "d", "pair": 2, "order": 2, "mode": "ON"},
        {"id": "e", "pair": 3, "order": 1, "mode": "ON"},
        {"id": "f", "pair": 3, "order": 2, "mode": "OFF"},
    ]}]}
    attempts = [{"id": name, "route": "fixed", "elapsed_ns": time, "verified": True}
                for name, time in zip("abcd", (120, 100, 100, 90), strict=True)]
    result, = compare(design, attempts)
    assert [row["slowdown_percent"] for row in result["pairs"]] == [20, -10, None]
    assert result["spread_percent"] == [-10, 20]
    assert result["mean_percent"] == 5
    attempts[3]["verified"] = False
    result, = compare(design, attempts)
    assert result["pairs"][1]["valid"] is False
    assert result["spread_percent"] is None
