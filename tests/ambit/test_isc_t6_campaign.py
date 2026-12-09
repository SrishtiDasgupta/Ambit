import pytest

from src.ambit.isc_t6_campaign import blocks, schedule, traffic


def test_t6_pairs_each_profile_against_its_own_off_arms():
    plan = schedule(4_569_000)
    assert len({row["slot"] for row in plan}) == 32
    assert [row["profile"] for row in plan if row["member"] == 1][:4] == [
        "default", "default-minus-dns", "default-minus-dns", "default",
    ]
    first_round = [dict(row, diagnostics=[], rank_body_times=[{"body_ns": 50}, {"body_ns": duration}])
                   for row, duration in zip(plan, (100, 103, 206, 200, 200, 202, 101, 100))]
    quartets, samples, differences = blocks(first_round, plan)
    assert len(quartets) == 8
    assert samples["default"] == pytest.approx([3])
    assert samples["default-minus-dns"] == pytest.approx([1])
    assert differences == [dict(round=1, percentage_points=pytest.approx(2))]
    assert len(quartets[-1]["incomplete"]) == 4


def test_t6_traffic_keeps_server_read_bytes_separate():
    before = dict(counters_monotonic_ns=10, packets={"ens3": [2, 3]},
                  nfs=dict(source="server:/export", normal_read_bytes=50, direct_read_bytes=0, server_read_bytes=30))
    after = dict(counters_monotonic_ns=2_000_000_010, packets={"ens3": [8, 7]},
                 nfs=dict(source="server:/export", normal_read_bytes=76, direct_read_bytes=0, server_read_bytes=32))
    row = {"hosts": {"white-lion-node2": {"before": before, "after": after}}}
    output = traffic(row, "ens3")["white-lion-node2"]
    assert output["nfs_device_packets_per_second"] == dict(rx=3, tx=2)
    assert output["nfs_read_bytes"]["normal_read_bytes"] == 26
    assert output["nfs_read_bytes"]["server_read_bytes"] == 2
