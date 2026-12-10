from collections import Counter

import pytest

from src.ambit.isc_hermes_login_burst import block_deltas, commands


def test_identical_balanced_arm_schedule():
    schedule = commands(1000)
    assert len(schedule) == len({row[1] for row in schedule}) == 1000
    assert sorted(Counter(row[0] for row in schedule).values()) == [166, 166, 167, 167, 167, 167]


def test_analysis_uses_two_arms_on_each_side_of_each_block():
    arms = [dict(block=1, position=i, mode=mode, total_ns=value,
                 calls=[dict(category="cat", latency_ns=value)])
            for i, (mode, value) in enumerate(zip(("off", "default", "default", "off"), (100, 120, 144, 120)), 1)]
    assert block_deltas(arms)["end_to_end"] == [20]
    assert block_deltas(arms)["cat"] == [20]
    assert block_deltas(arms[:-1])["end_to_end"] == []


def test_f21_runtime_is_bound_to_f2_predecessor_and_observer():
    from src.ambit.isc_hermes_login_burst import select_burst_runtime

    f2 = "a" * 64
    observer = "b" * 64
    f21 = "c" * 64
    artifacts = {"runtime.pyz": f2, "observer.so": observer}
    candidate = dict(version="F2.1", predecessor_sha256=f2,
                     unchanged_observer_sha256=observer, runtime_sha256=f21)
    assert select_burst_runtime(artifacts, f2, None) == f2
    assert select_burst_runtime(artifacts, f2, candidate) == f21
    with pytest.raises(ValueError, match="predecessor"):
        select_burst_runtime(artifacts, "d" * 64, candidate)
    with pytest.raises(ValueError, match="observer"):
        select_burst_runtime({**artifacts, "observer.so": "d" * 64}, f2, candidate)


def test_report_rejects_an_earlier_release_smoke(tmp_path):
    import json

    from src.ambit.isc_hermes_login_burst_report import publish

    run = tmp_path / "run.json"
    smoke = tmp_path / "smoke.json"
    run.write_text(json.dumps({"experiment_release": {"version": "F2.1"}, "arms": []}))
    smoke.write_text(json.dumps({"experiment_release": {"version": "F2"}, "arms": []}))
    with pytest.raises(ValueError, match="differs from smoke"):
        publish(run, smoke)
