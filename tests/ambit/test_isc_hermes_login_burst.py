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
