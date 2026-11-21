"""Explicit time-bounded testing removes count gates without rewriting old plans."""
import json
from types import SimpleNamespace

import pytest

from src.ambit import lammps_paired_diagnostic as pair
from src.ambit import lammps_agent_controller_cli as cli
from tests.ambit.test_lammps_selected_workflow_roles import configuration as selected_configuration


def configuration():
    return dict(selected_configuration(['agentic']), schema_version='ambit.lammps-paired-diagnostic-config/v0.4',
                count_policy='time-bounded-v0.1', maximum_turns=None, controller_seconds=1860, provider_request_timeout_seconds=180)


def test_explicit_time_bounded_launch_has_no_count_argument_and_pins_new_contract():
    cfg = configuration()
    pair.validate_configuration(cfg)
    documents = pair.build_documents(cfg)
    launch = json.loads(documents['agentic-launch.json'])
    assert '--time-bounded-testing' in launch['argv']
    assert '--maximum-turns' not in launch['argv']
    assert '--development-diagnostic' not in launch['argv']
    assert launch['timeout_seconds'] == cfg['controller_seconds']
    contract = json.loads(documents['agentic-tool-contract.json'])
    assert contract['contract_version'] == 'lammps-workflow-tools:0.13'
    assert contract['action_limit'] is None
    assert contract['submission_limit'] is None
    assert contract['retry_limit'] is None
    assert all(rule['occurrence_limit'] is None for rule in contract['tools'])
    assert contract['wall_time_limit_seconds'] == 1800
    assert launch['timeout_seconds'] == 1860


def test_deterministic_and_agent_launches_share_time_policy_and_task_information():
    by_role = {}
    for role in ('deterministic', 'agentic'):
        cfg = dict(configuration(), workflow_roles=[role])
        documents = pair.build_documents(cfg)
        launch = json.loads(documents[role + '-launch.json'])
        assert '--time-bounded-testing' in launch['argv']
        assert '--maximum-turns' not in launch['argv']
        shared = ['--task-prompt-sha256', '--task-specification-sha256', '--mpi-ranks',
                  '--nodes', '--min-nodes', '--time-limit-seconds']
        by_role[role] = (launch['timeout_seconds'], documents[role + '-tool-contract.json'],
                         [launch['argv'][launch['argv'].index(option) + 1] for option in shared])
    assert by_role['deterministic'] == by_role['agentic']


@pytest.mark.parametrize('changes', [
    {'maximum_turns': 16}, {'count_policy': 'other'}, {'count_policy': None},
    {'workflow_roles': ['deterministic', 'agentic']}, {'agent_interface': 'structured-tools'},
    {'development_provider_recovery': True},
])
def test_time_bounded_testing_requires_its_explicit_frozen_policy(changes):
    cfg = dict(configuration(), **changes)
    with pytest.raises(ValueError):
        pair.validate_configuration(cfg)


def test_old_selection_keeps_its_declared_count_bound_and_rejects_new_policy():
    cfg = selected_configuration(['agentic'])
    pair.validate_configuration(cfg)
    launch = json.loads(pair.build_documents(cfg)['agentic-launch.json'])
    assert '--maximum-turns' in launch['argv']
    assert '--time-bounded-testing' not in launch['argv']
    cfg['count_policy'] = 'time-bounded-v0.1'
    with pytest.raises(ValueError):
        pair.validate_configuration(cfg)


@pytest.mark.parametrize('count_limit,development,interface', [
    (16, False, 'command-capable'), (None, True, 'command-capable'),
    (None, False, 'structured-tools'), (None, False, None),
])
def test_time_bounded_cli_rejects_conflicting_or_implicit_policy(count_limit, development, interface):
    with pytest.raises(ValueError):
        cli._contract_version(SimpleNamespace(time_bounded_testing=True, maximum_turns=count_limit,
            development_diagnostic=development, interface=interface))


def test_time_bounded_cli_selects_explicit_new_contract_without_new_magic_cap():
    assert cli._contract_version(SimpleNamespace(time_bounded_testing=True, maximum_turns=None,
        development_diagnostic=False, interface='command-capable')) == '0.13'
    assert cli._contract_version(SimpleNamespace(time_bounded_testing=False, maximum_turns=16,
        development_diagnostic=False, interface='command-capable')) == '0.9'


@pytest.mark.parametrize('time_bounded', [False, True])
def test_prepare_template_freezes_explicit_count_policy_without_changing_old_default(time_bounded):
    from pathlib import Path
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    cfg = selected_configuration(['agentic'])
    plays = yaml.safe_load((Path(__file__).parents[2] / 'deploy/ansible/lammps_paired_diagnostic_v02.yml').read_text())
    expression = next(task['ansible.builtin.copy']['content'] for task in plays[1]['tasks']
                      if task.get('name') == 'Freeze the paired launch configuration')
    env = NativeEnvironment()
    env.filters['bool'] = bool
    env.filters['to_json'] = lambda value, **kw: json.dumps(value, **kw)
    actual = env.from_string(expression).render(ambit_pair_id=cfg['pair_id'], pair_assets=cfg['asset_root'],
        pair_data=cfg['data_root'], pair_sources=cfg['sources'], pair_live_observers=cfg['observer_profiles'],
        pair_excluded=cfg['excluded_nodes'], ambit_pair_model_id=cfg['model_id'],
        ambit_pair_api_key_file=cfg['api_key_file'], ambit_workflow_roles=['agentic'],
        ambit_pair_time_bounded_testing=time_bounded)
    actual = actual if isinstance(actual, dict) else json.loads(actual)
    pair.validate_configuration(actual)
    if time_bounded:
        assert actual['schema_version'] == 'ambit.lammps-paired-diagnostic-config/v0.4'
        assert actual['maximum_turns'] is None
        assert actual['count_policy'] == 'time-bounded-v0.1'
    else:
        assert actual['schema_version'] == 'ambit.lammps-paired-diagnostic-config/v0.3'
        assert actual['maximum_turns'] == 16
        assert 'count_policy' not in actual


def test_time_bounded_prepare_uses_exact_new_contract_fixture():
    from pathlib import Path
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    root = Path(__file__).parents[2]
    expected = pair.agent_contract_payload(configuration())
    assert (root / 'deploy/ansible/lammps_workflow_tool_contract_time_bounded_v01.json').read_bytes() == expected
    plays = yaml.safe_load((root / 'deploy/ansible/lammps_paired_diagnostic_v02.yml').read_text())
    source = next(row['source'] for row in plays[1]['vars']['pair_fixtures'] if row['name'] == 'tool-contract')
    env = NativeEnvironment()
    env.filters['bool'] = bool
    selected = env.from_string(source).render(playbook_dir='/deploy', ambit_pair_time_bounded_testing=True)
    assert selected == '/deploy/lammps_workflow_tool_contract_time_bounded_v01.json'
    legacy = env.from_string(source).render(playbook_dir='/deploy')
    assert legacy == '/deploy/lammps_workflow_tool_contract_v02.json'
