from scripts.prepare_isc_overhead_figure_overlay_v01 import update_cell


def test_new_arm_values_do_not_override_policy_gate():
    prior = dict(comparable=False, pair="D-C", source_value={}, destination_value={}, displayed_point=None)
    arms = [dict(total=8, subtotal=8, bounds=[8, 8]), dict(total=10, subtotal=10, bounds=[10, 10])]
    row = update_cell(prior, arms, {"point": None}, "new", {"sha256": "p"})
    assert row["arm_difference"] == 2 and row["displayed_point"] is None
    assert row["previous"]["displayed_point"] is None


def test_zero_cost_contrast_is_exact():
    prior = dict(comparable=True, pair="B-C", source_value={}, destination_value={}, displayed_point=None)
    arms = [dict(total=10, subtotal=10), dict(total=10, subtotal=10)]
    row = update_cell(prior, arms, {"point": 0.0}, "new", {})
    assert row["displayed_point"] == 0 and row["signed_value_exact"]
