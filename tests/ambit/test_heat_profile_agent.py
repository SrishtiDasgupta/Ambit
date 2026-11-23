import json
import runpy
from types import SimpleNamespace

import pytest

from src.ambit.heat_profile_agent import TASK, action, blocks, request, source_refusal
from src.ambit import heat_profile_agent, noaa_oisst_controller


def test_frozen_order_and_new_conversation():
    assert [''.join(t['profile'] for t in block['order']) for block in blocks()] == [
        'ADDA', 'DAAD', 'ADDA', 'DAAD', 'ADDA']
    assert len({t['trial'] for block in blocks() for t in block['order']}) == 20
    a, d = request('A', []), request('D', [])
    assert a['tools'] == d['tools'] and a['messages'][1] == d['messages'][1] == {'role': 'user', 'content': TASK}
    assert a['messages'][-1] != d['messages'][-1]
    assert 'exp(x+y)' not in str(a) and '14834' not in str(d)


def test_restrict_seed_to_trial_and_apply_profile_before_submission():
    warm = dict(action='submit', grid=129, start='direct', artifact='field-001')
    assert action(warm, ()) == warm
    assert source_refusal(warm, 'D', {'field-001'})
    assert source_refusal(warm, 'A', set())
    assert source_refusal(warm, 'A', {'field-001'}) is None
    assert source_refusal(dict(warm, start='staged'), 'D', {'field-001'}) is None
    with pytest.raises(ValueError):
        action(dict(warm, grid=65), ())
    with pytest.raises(ValueError):
        action(dict(warm, artifact='../other-trial'), ())


def test_controller_journals_its_own_start_and_model_failure(tmp_path):
    backend = runpy.run_path('deploy/ansible/files/heat_profile_agent_v01.py')
    fixed = runpy.run_path('deploy/ansible/files/cavity_fixed_v01.py')
    driver = SimpleNamespace(EXECUTOR=fixed['EXECUTOR'], wait_for_job=fixed['wait_for_job'], digest=fixed['digest'])
    case = tmp_path / 'run' / 't01'
    case.mkdir(parents=True)
    private = case.parent / 'private' / 't01'
    private.mkdir(parents=True)

    def provider_failure(*_args, **_options):
        raise noaa_oisst_controller.ProviderError('provider returned HTTP 429')

    provider = SimpleNamespace(Journal=noaa_oisst_controller.Journal, model_action=provider_failure,
                               run_turns=noaa_oisst_controller.run_turns)
    result, jobs = backend['run_trial']((case, None, None, None, None, None, None), dict(trial='t01', profile='A'),
        {'driver.py': driver, 'checker.py': None, 'agent.py': heat_profile_agent, 'provider.py': provider},
        '', private / 'journal')
    assert result['outcome'] == {'state': 'provider-failed', 'reason': 'provider returned HTTP 429'}
    assert not jobs
    events = [json.loads(path.read_bytes()) for path in sorted((private / 'journal').glob('*.json'))]
    assert [event['kind'] for event in events] == ['trial-start', 'controller-failed', 'trial-end']
