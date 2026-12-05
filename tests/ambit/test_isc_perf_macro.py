from src.ambit.isc_perf_macro import arms, stage_name


def test_fixed_macro_comparisons_have_independent_off_arms_and_alternating_order():
    rows = arms()
    assert len(rows) == len({row["id"] for row in rows}) == 24
    for level in ("full", "core"):
        for route in ("noaa", "lammps"):
            subset = [row for row in rows if row["setting"] == level and row["workload"] == route]
            assert [row["mode"] for row in subset] == ["ON", "OFF", "OFF", "ON", "ON", "OFF"]
    assert stage_name("full") == "obs-stage-isc-e1-native-001"
    assert stage_name("core") == "obs-stage-isc-p0-core"
