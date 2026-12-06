from collections import Counter

from src.ambit.isc_d3_campaign import collector_delta, schedule
from src.ambit.isc_d3_replay import phase, tally


def test_six_adjacent_pairs_per_single_node():
    cases = list(schedule())
    assert len(cases) == 36
    for i in range(0, len(cases), 4):
        cells = cases[i:i+4]
        assert len({c[:2] for c in cells}) == 1
        assert [c[3] for c in cells] == ["off", "default", "default", "off"]
    assert set(Counter(c[0] for c in cases if c[3] == "default").values()) == {6}


def test_phase_counts_job_and_other_cgroups_with_boundary_slack():
    bounds = phase([dict(begin={"observed_boottime_ns":100},
                         end={"observed_boottime_ns":210}, body_ns=106)])
    assert bounds["inner"] == [104,206]
    got = tally([(99,4),(101,4),(104,4),(109,5),(209,0),(210,4)], bounds, {4})
    assert got["records"] == 4 and got["possible_boundary_records"] == 2
    assert got["verified_rank_cgroup_share"] == .5


def test_cpu_delta_checks_process_lifetime():
    begin = dict(pid=4,start_ticks=9,hz=100,ticks=23)
    before = {"collector_cpu":{"filesystem":begin}}
    after = {"collector_cpu":{"filesystem":dict(begin,ticks=78)}}
    assert collector_delta(before,after)=={"filesystem":.55}
    after["collector_cpu"]["filesystem"]["start_ticks"] = 12
    assert collector_delta(before,after)=={"filesystem":None}
