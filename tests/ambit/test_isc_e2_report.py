import pytest

from src.ambit.isc_e2_report import allocation, paired, questions


def test_allocation_comes_from_numeric_step_records():
    ordinary = dict(job='10', ranks=8, hosts=['wrong'], accounting=[
        ['10.batch', 'COMPLETED', '0:0', '1', 'white-lion-node1', '', ''],
        ['10.0', 'COMPLETED', '0:0', '8', 'white-lion-node[1-2,4-5]', '', '']])
    assert allocation(ordinary) == ['white-lion-node1', 'white-lion-node2', 'white-lion-node4', 'white-lion-node5']
    ordinary['accounting'][1][4] = 'white-lion-node[1-6]'
    with pytest.raises(ValueError):
        allocation(ordinary)


def test_absent_native_evidence_and_science_failure_are_separate():
    ordinary = dict(route='noaa', ranks=8, job='10', science={'passed': True})
    operands = {'preparation':{'inputs':[{'date':'2023-05-03'}]}, 'ranks':[]}
    result = questions(ordinary, operands, {})
    assert result['Q1']['observed_rank_operands'] == 0
    assert result['Q2']['status'] == 'unknown'
    assert result['Q5']['status'] == 'unknown'
    assert result['Q7']['status'] == 'ineligible'
    ordinary['science']['passed'] = False
    result = questions(ordinary, operands, {})
    assert result['Q2']['status'] == 'ineligible'
    assert result['Q7']['status'] == 'unknown'


def test_pairs_use_assigned_neighbor_even_if_it_failed():
    rows = [dict(route='x', slot=str(i), index=i, mode=m, phase_seconds=p, total_seconds=p, science_pass=bool(p))
            for i,(m,p) in enumerate(zip(['off','full','full','off'], [None,20,30,25]))]
    result = paired(rows)
    assert result[0]['adjacent_off'] == '0' and result[0]['phase_percent'] is None
    assert result[1]['adjacent_off'] == '3' and result[1]['phase_percent'] == pytest.approx(20)
