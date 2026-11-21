"""Separate launch selection must never execute the unselected companion."""
import json

import pytest

from src.ambit import lammps_paired_diagnostic as pair
from tests.ambit.test_paired_passive_generation import passive_configuration


def configuration(roles):
    return dict(passive_configuration(),
        schema_version='ambit.lammps-paired-diagnostic-config/v0.3',
        workflow_roles=roles, agent_interface='command-capable')


@pytest.mark.parametrize('roles', [[], ['other'], ['agentic', 'deterministic'],
    ['agentic', 'agentic'], 'agentic', None])
def test_invalid_role_selection_is_refused_before_execution(roles, monkeypatch):
    monkeypatch.setattr(pair, 'check_passive_submission_host',
        lambda cfg: pytest.fail('invalid selection reached host inspection'))
    with pytest.raises(ValueError):
        pair.prepare(configuration(roles))
    with pytest.raises(ValueError):
        pair.run(configuration(roles))


@pytest.mark.parametrize('roles', [['agentic'], ['deterministic'], ['deterministic', 'agentic']])
def test_only_selected_commands_and_intents_are_published(roles):
    cfg = configuration(roles)
    documents = pair.build_documents(cfg)
    assert {name.removesuffix('-launch.json') for name in documents if name.endswith('-launch.json')} == set(roles)
    assert {name.removesuffix('-command-environment.json') for name in documents
        if name.endswith('-command-environment.json')} == set(roles)
    assert ('agentic-tool-contract.json' in documents) == ('agentic' in roles)
    plans = pair.observation_run_plans(cfg)
    assert [plan.run_id for plan in plans] == [cfg['pair_id'] + '-' + role for role in roles]
    for role in roles:
        launch = json.loads(documents[role + '-launch.json'])
        assert launch['run_id'] == cfg['pair_id'] + '-' + role
        assert ('--model-id' in launch['argv']) == (role == 'agentic')


def test_old_passive_configuration_keeps_pair_default_and_rejects_selection():
    cfg = passive_configuration()
    assert pair.selected_workflow_roles(cfg) == ('deterministic', 'agentic')
    assert set(pair.summarize_receipts(cfg, {})['cases']) == set(pair.ROLES)
    assert 'workflow_roles' not in pair.summarize_receipts(cfg, {})
    cfg['workflow_roles'] = ['agentic']
    with pytest.raises(ValueError):
        pair.validate_configuration(cfg)
    cfg = configuration(['agentic'])
    del cfg['workflow_roles']
    with pytest.raises(ValueError):
        pair.validate_configuration(cfg)


@pytest.mark.parametrize('role', ['agentic', 'deterministic'])
def test_prepare_creates_only_selected_scopes_plans_and_registry_entries(tmp_path, monkeypatch, role):
    from src.ambit import controller_passive_executable_capture as executable
    from src.ambit import production_native_run_registry as registry
    cfg = configuration([role])
    root = tmp_path / 'evidence'
    groups = tmp_path / 'cgroups'
    monkeypatch.setattr(pair.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(pair, 'check_passive_submission_host', lambda cfg: None)
    monkeypatch.setattr(pair, '_trusted_file', lambda *args, **kwargs: b'{}')
    monkeypatch.setattr(executable, 'decode_passive_executable_profile', lambda payload: {})
    monkeypatch.setattr(pair, 'evidence_root', lambda cfg: root)
    monkeypatch.setattr(pair, '_CGROUP', groups)
    monkeypatch.setattr(pair, '_capture_root', lambda cfg: root / 'captures')
    monkeypatch.setattr(pair, '_launch_root', lambda cfg: root / 'launches')
    registered = []
    class Registry:
        def __init__(self, **kwargs):
            pass
        def register(self, plan):
            registered.append(plan)
    monkeypatch.setattr(registry, 'ProductionNativeRunRegistry', Registry)
    written = {}
    def write(path, payload, **kwargs):
        assert path not in written
        written[path] = payload
    monkeypatch.setattr(pair, 'write_once', write)
    report = pair.prepare(cfg)
    assert report['jobs_submitted'] == 0
    assert sorted(path.name for path in (groups / cfg['pair_id']).iterdir()) == [role]
    assert [plan.run_id for plan in registered] == [cfg['pair_id'] + '-' + role]
    assert root / role / 'observation-intent.json' in written
    companion = 'deterministic' if role == 'agentic' else 'agentic'
    assert not (root / companion).exists()
    assert not any(companion in path.name for path in written)
    assert root / 'launches' / (cfg['pair_id'] + '-' + role + '.json') in written


@pytest.mark.parametrize('role', ['agentic', 'deterministic'])
def test_selected_run_starts_and_queries_only_selected_controller(tmp_path, monkeypatch, role):
    cfg = configuration([role])
    root = tmp_path / 'evidence'
    root.mkdir()
    (root / 'configuration.json').write_bytes(pair._canonical(cfg))
    groups = tmp_path / 'cgroups'
    (groups / cfg['pair_id'] / role).mkdir(parents=True)
    # No companion cgroup exists: even inspecting it would fail this test.
    monkeypatch.setattr(pair, '_CGROUP', groups)
    monkeypatch.setattr(pair, 'evidence_root', lambda cfg: root)
    monkeypatch.setattr(pair.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(pair, 'check_passive_submission_host', lambda cfg: None)
    handle = type('Receiver', (), {'poll': lambda self: None})()
    monkeypatch.setattr(pair, '_start_receiver', lambda *args: handle)
    stopped = []
    monkeypatch.setattr(pair, '_stop_receiver', lambda item: stopped.append(item))
    monkeypatch.setattr(pair, '_controller_scope_populated', lambda path: False)
    calls = []
    def client(receiver, module, arguments):
        calls.append(tuple(arguments[:2]))
        return {'disposition': 'completed', 'result': {'launch_result': {'process_returncode': 0}}}
    monkeypatch.setattr(pair, '_client', client)
    report = pair.run(cfg)
    assert calls == [('start', cfg['pair_id'] + '-' + role), ('status', cfg['pair_id'] + '-' + role)]
    assert list(report['cases']) == [role]
    assert report['schema_version'] == 'ambit.lammps-paired-diagnostic/v0.3'
    assert report['workflow_roles'] == [role]
    assert report['scientific_measurement'] is False
    assert stopped == [handle]
    progress = [json.loads(line) for line in (root / 'progress.jsonl').read_text().splitlines()]
    assert list(progress[-1]['cases']) == [role]
    assert pair.ROLES == ('deterministic', 'agentic')
    with pytest.raises(ValueError, match='already started'):
        pair.run(cfg)


def test_selected_run_pins_request_timeout_without_thirty_attempt_recovery():
    cfg = configuration(['agentic'])
    cfg['provider_request_timeout_seconds'] = 180
    cfg['development_provider_recovery'] = False
    pair.validate_configuration(cfg)
    documents = pair.build_documents(cfg)
    launch = json.loads(documents['agentic-launch.json'])
    argv = launch['argv']
    assert argv[argv.index('--http-timeout-seconds') + 1] == '180'
    assert '--development-diagnostic' not in argv
    assert launch['timeout_seconds'] == cfg['controller_seconds']


@pytest.mark.parametrize('invalid', [True, 0, 601, 180.0, '180'])
def test_invalid_request_timeout_is_rejected_before_launch(invalid):
    cfg = configuration(['agentic'])
    cfg['provider_request_timeout_seconds'] = invalid
    with pytest.raises(ValueError, match='timeout'):
        pair.validate_configuration(cfg)


def test_legacy_config_cannot_silently_change_request_timeout():
    cfg = passive_configuration()
    cfg['provider_request_timeout_seconds'] = 180
    with pytest.raises(ValueError, match='timeout'):
        pair.validate_configuration(cfg)
