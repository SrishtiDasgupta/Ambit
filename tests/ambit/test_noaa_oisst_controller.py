import json
from pathlib import Path

import pytest

from src.ambit import noaa_oisst_controller as controller


def test_sensor_qualification_is_one_fixed_trial_per_requested_route_and_profile():
    assert controller.study_cells('qualify') == (
        controller.Trial('fixed-direct-1', 'partial', 'fixed', 'direct', 'allow'),
        controller.Trial('fixed-staged-1', 'partial', 'fixed', 'staged', 'deny'),
    )


def test_exact_action_contract_rejects_outside_dates_paths_and_invented_routes():
    dates = ('2023-05-01', '2023-05-02')
    assert controller.validate_action({'action': 'fetch_dates', 'dates': [dates[1]]}, dates) == {
        'action': 'fetch_dates', 'dates': [dates[1]],
    }
    for action in [
        {'action': 'fetch_dates', 'dates': ['../x']},
        {'action': 'fetch_dates', 'dates': [dates[0], dates[0]]},
        {'action': 'fetch_dates', 'dates': [dates[0]], 'destination': '/tmp/x'},
        {'action': 'submit', 'route': 'guess'},
        {'action': 'inspect_cache', 'args': {}},
    ]:
        with pytest.raises(ValueError):
            controller.validate_action(action, dates)


@pytest.mark.parametrize('missing', [[], ['2023-05-02']])
def test_fixed_policy_fetches_only_the_missing_inputs(missing):
    assert controller.fixed_action([]) == {'action': 'inspect_cache'}
    history = [{'action': {'action': 'inspect_cache'}, 'result': {'missing': missing}}]
    if missing:
        assert controller.fixed_action(history) == {'action': 'fetch_dates', 'dates': missing}
        history.append({'action': {'action': 'fetch_dates', 'dates': missing}, 'result': {'state': 'verified'}})
    assert controller.fixed_action(history) == {'action': 'submit', 'route': 'staged'}


def test_provider_action_accepts_one_named_call_and_rejects_wrong_model():
    value = {'model': controller.MODEL, 'choices': [{'message': {'tool_calls': [
        {'function': {'name': 'ambit_next_action', 'arguments': json.dumps({'action': 'submit', 'route': 'direct'})}},
    ]}}]}
    assert controller.decode_provider_action(json.dumps(value).encode()) == {'action': 'submit', 'route': 'direct'}
    with pytest.raises(controller.ProviderError, match='model'):
        controller.decode_provider_action(json.dumps({**value, 'model': 'different-model'}).encode())
    value['choices'][0]['message']['tool_calls'] *= 2
    with pytest.raises(ValueError, match='one tool'):
        controller.decode_provider_action(json.dumps(value).encode())


def test_controller_preserves_invalid_choice_and_dispatches_only_valid_actions(tmp_path):
    actions = iter([{'action': 'fetch_dates', 'dates': ['other']}, {'action': 'inspect_cache'},
                    {'action': 'submit', 'route': 'direct'}])
    executed = []

    def dispatch(action):
        executed.append(action)
        return {'state': 'scientific-pass', 'job_id': '45'} if action['action'] == 'submit' else {'missing': []}

    result = controller.run_turns(lambda *_: next(actions), dispatch, ('2023-05-01',),
                                  controller.Journal(tmp_path), deadline=float('inf'))
    assert result['state'] == 'scientific-pass'
    assert [a['action'] for a in executed] == ['inspect_cache', 'submit']
    events = [json.loads(p.read_text()) for p in sorted(Path(tmp_path).glob('*.json'))]
    assert [e['kind'] for e in events] == ['rejected', 'dispatch', 'result', 'dispatch', 'result']


def test_policy_study_freezes_the_same_cache_and_counterbalances_fixed_routes():
    cells = controller.study_cells('fixed')
    assert [cell.route for cell in cells] == ['direct', 'staged', 'staged', 'direct']
    assert {cell.profile for cell in cells} == {'allow'}
    assert {cell.cache for cell in cells + controller.study_cells('agent')} == {'partial'}
    assert [(cell.profile, cell.route) for cell in controller.study_cells('agent')] == [
        ('allow', None), ('deny', None),
    ]


def test_repetitions_freeze_ten_fresh_trials_per_profile_in_balanced_pairs():
    cells = [cell for block in range(1, 6) for cell in controller.study_cells('repeat', block)]
    assert len(cells) == len({cell.name for cell in cells}) == 20
    assert [cell.profile for cell in cells] == ['allow', 'deny', 'deny', 'allow'] * 5
    for profile in ('allow', 'deny'):
        assert [cell.name for cell in cells if cell.profile == profile] == [
            f'agent-{profile}-{pair}' for pair in range(1, 11)]
    assert {cell.cache for cell in cells} == {'partial'}
    with pytest.raises(ValueError, match='block'):
        controller.study_cells('repeat', 6)


def test_direct_first_inspects_then_submits_without_staging():
    first = controller.fixed_action([], route='direct')
    assert first == {'action': 'inspect_cache'}
    assert controller.fixed_action([{'action': first, 'result': {'missing': ['2023-05-03']}}],
                                   route='direct') == {'action': 'submit', 'route': 'direct'}


def test_agent_requests_use_equal_tools_and_verbatim_science_prompt():
    requests = [controller.model_request([], ('2023-05-01',), profile) for profile in ('allow', 'deny')]
    assert requests[0]['tools'] == requests[1]['tools'] == [controller.TOOL]
    assert requests[0]['messages'][0] == requests[1]['messages'][0]
    for request, profile in zip(requests, ('allow', 'deny')):
        task, facts = request['messages'][1:]
        assert task['content'] == controller.POLICY_TASK
        assert json.loads(facts['content'])['execution_profile']['direct_worker_reads_permitted'] == (profile == 'allow')


def test_policy_gate_requires_valid_pairs_and_a_tradeoff_beyond_order():
    def row(route, seconds):
        return {'route': route, 'state': 'scientific-pass', 'elapsed_seconds': seconds,
                'objects': {'archive': 8 if route == 'direct' else 2,
                            'worker_shared_input_reads': 0 if route == 'direct' else 8}}
    gate = controller.assess_fixed_routes
    cells = [row('direct', 2), row('staged', 5), row('staged', 6), row('direct', 3)]
    assert gate(cells)['admit_agent_qualification']
    assert not gate([*cells[:3], row('direct', 7)])['admit_agent_qualification']
    assert not gate(cells[:2])['admit_agent_qualification']


def test_denied_direct_request_is_recorded_without_reaching_slurm(tmp_path, monkeypatch):
    def unexpected_submit(*args, **kwargs):
        pytest.fail('denied direct request reached Slurm')

    monkeypatch.setattr(controller.subprocess, 'run', unexpected_submit)
    backend = controller.Backend(tmp_path, tmp_path, controller.Journal(tmp_path), float('inf'),
                                 {'read_manifest': lambda _: []}, 'deny')
    assert backend.submit('direct')['state'] == 'profile-refused'
    assert list(tmp_path.iterdir()) == []
