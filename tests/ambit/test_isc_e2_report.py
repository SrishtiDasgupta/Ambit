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


def test_publication_compares_observed_paired_seconds_to_frozen_prediction(tmp_path, monkeypatch):
    import json
    from src.ambit import isc_e2_campaign as campaign

    monkeypatch.setattr(campaign, 'DEST', tmp_path)
    monkeypatch.setattr(campaign, 'WORK', tmp_path)
    monkeypatch.setattr(campaign, 'HOSTS', [])
    monkeypatch.setattr(campaign, 'CASES', ['noaa'])
    modes = ['off', 'default', 'default', 'off', 'off', 'full', 'full', 'off']
    monkeypatch.setattr(campaign, 'abba', lambda: modes)
    prediction = {p: {'expected_extra_seconds': 0.1} for p in ('default', 'full')}
    (tmp_path/'frozen-work.json').write_text(json.dumps({'predictions': {'NOAA': prediction}}))
    for index, (mode, seconds) in enumerate(zip(modes, [200, 202, 205, 201, 202, 205, 208, 203])):
        name = f'arm-noaa-{index+1:02d}'
        ordinary = dict(slot=name, route='noaa', ranks=8, job=str(index+1),
                        total_begin_ns=100, total_end_ns=100+seconds*10**9,
                        science=dict(passed=True, body_ns=seconds*10**9))
        path = tmp_path/(name+'.record.json')
        path.write_text(json.dumps(dict(index=index, mode=mode, ordinary=ordinary)))
    campaign.publish()
    summary = (tmp_path/'summary.md').read_text()
    assert 'measured 3.0000 s median paired difference' in summary
    assert 'measured 4.0000 s median paired difference' in summary
    assert json.loads((tmp_path/'receipt.json').read_text())['arms'] == 8
