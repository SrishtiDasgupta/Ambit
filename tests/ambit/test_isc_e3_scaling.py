import pytest

from src.ambit.isc_e3_scaling import ASSIGNMENTS, operator, schedule, statistics_for_blocks
from src.ambit.isc_e2_report import allocation


def test_frozen_e3_scaling_plan_has_no_jobs_on_spare():
    rows = schedule(operator.load(ASSIGNMENTS)['e3_scaling'], 1_750_000)
    assert len(rows) == 60
    assert {(row['nodes'], row['ranks_per_node']) for row in rows} == {(1, 8), (2, 8), (4, 8), (8, 8), (8, 1)}
    assert all({'white-lion-node9', 'white-lion-node-small'}.isdisjoint(row['e3_nodes']) for row in rows)
    assert len(statistics_for_blocks(rows, {})) == 15


def test_physical_host_uses_slowest_rank_across_guest_group():
    rows = schedule(operator.load(ASSIGNMENTS)['e3_scaling'], 1_750_000)
    block = [row for row in rows if (row['nodes'], row['ranks_per_node'], row['replication']) == (2, 8, 1)]
    records = {}
    for spec, first, second in zip(block, (100, 120, 120, 100), (130, 130, 130, 130)):
        sizes = [first, second]
        hosts = spec['e3_nodes']
        ranks = [dict(rank=i, scientific_rank=i % 8, host=hosts[i], cpus=[0], body_ns=sizes[i]) for i in range(2)]
        steal = {host: {'percent': 5.1 if spec is block[1] else 5.0} for host in hosts}
        records[spec['slot']] = dict(diagnostics=[], phase_seconds=130, total_seconds=150, steal_percent=steal,
                                     scaling=dict(ranks=ranks, hosts={host: {'nova_hostId': 'one-physical-host'} for host in hosts}))
    row, = statistics_for_blocks(block, records)
    assert row['high_steal']
    assert row['guest']['white-lion-node1']['mean_percent'] == pytest.approx(20)
    assert row['nova_host']['one-physical-host']['mean_percent'] == 0


def test_e3_allocation_extends_only_the_e3_parser_limit():
    ordinary = dict(job='10', accounting=[['10.0', 'COMPLETED', '0:0', '64', 'white-lion-node[1-8]']])
    with pytest.raises(ValueError):
        allocation(ordinary)
    assert len(allocation(ordinary, max_worker=8)) == 8
