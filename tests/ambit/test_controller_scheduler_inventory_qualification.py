from __future__ import annotations

from pathlib import Path
import re
from types import SimpleNamespace

import pytest
import yaml

from src.ambit import controller_scheduler_inventory_qualification as qualification


@pytest.mark.parametrize('case,registered,completed,pending', [
    ('completed-query', 1, 1, 0), ('concurrent-queries', 2, 2, 0),
    ('before-command', 1, 0, 1), ('before-completion', 1, 0, 1),
])
def test_frozen_case_expectations_preserve_interrupted_attempts(case, registered, completed, pending):
    expected = qualification.case_contract(case)
    assert (expected['registered'], expected['completed'], expected['pending']) == (registered, completed, pending)
    assert expected['slurm_submissions'] == 0
    assert expected['scientific_measurement'] is False


def test_uncompleted_command_result_does_not_become_inventory_completion():
    inventory = {'registered_inventory_closed': True, 'registered_attempt_count': 1,
                 'completed_attempt_count': 0, 'pending_attempt_count': 1,
                 'all_scheduler_access_covered': False, 'not_applicable_established': False,
                 'full_workflow_qualified': False}
    qualification.validate_counts('before-completion', inventory)
    with pytest.raises(ValueError, match='counts'):
        qualification.validate_counts('before-completion', {**inventory, 'completed_attempt_count': 1, 'pending_attempt_count': 0})
    with pytest.raises(ValueError, match='scope'):
        qualification.validate_counts('before-completion', {**inventory, 'all_scheduler_access_covered': True})


def test_unknown_cases_fail_closed():
    with pytest.raises(ValueError, match='unsupported'):
        qualification.case_contract('submit-job')


def inventory_configuration():
    from tests.ambit.test_controller_capture_qualification import configuration
    return {**configuration(), 'schema_version': qualification.CONFIG_SCHEMA,
            'scheduler_command': '/opt/ambit/qualification/scontrol',
            'scheduler_command_sha256': '5' * 64, 'query_job_id': 2147483647}


def test_inventory_configuration_has_its_own_closed_version_and_preserves_shared_pins():
    value = inventory_configuration()
    assert qualification._configuration(value) == value
    from tests.ambit.test_controller_capture_qualification import configuration
    assert qualification._base_configuration(value) == configuration()


@pytest.mark.parametrize('change', [
    {'query_job_id': True}, {'query_job_id': 0}, {'query_job_id': 2147483648},
    {'scheduler_command_sha256': 'bad'}, {'scheduler_command': '/opt/../tmp/scontrol'},
    {'scheduler_command': '/bin/sh'}, {'extra': 1}, {'schema_version': 'ambit.controller-capture-qualification-configuration/v0.5'},
])
def test_inventory_configuration_refuses_unsupported_inputs(change):
    with pytest.raises(ValueError):
        qualification._configuration({**inventory_configuration(), **change})


def test_driver_barrier_registers_before_release_and_completes_only_after_release(tmp_path):
    calls = []
    class Client:
        def begin(self, request, destination):
            calls.append('trusted-begin')
            return 7
        def complete(self, result):
            calls.append('trusted-complete')
    def barrier(name):
        calls.append(name)
    client = qualification.BarrierInventory(Client(), barrier)
    assert client.begin(object(), tmp_path) == 7
    client.complete(object())
    assert calls == ['trusted-begin', 'command', 'completion', 'trusted-complete']


@pytest.mark.parametrize('stage', ['command', 'completion'])
def test_barrier_failure_cannot_send_a_later_acknowledgement(tmp_path, stage):
    calls = []
    class Client:
        def begin(self, request, destination):
            calls.append('begin')
            return 1
        def complete(self, result):
            calls.append('complete')
    def barrier(name):
        if name == stage:
            raise TimeoutError('held qualification barrier')
    client = qualification.BarrierInventory(Client(), barrier)
    with pytest.raises(TimeoutError):
        client.begin(object(), tmp_path)
        client.complete(object())
    assert calls == ['begin']


@pytest.mark.parametrize('stage', ['command', 'completion'])
def test_interrupted_barrier_preserves_the_real_production_gateway_state(tmp_path, stage):
    from tests.ambit.test_controller_scheduler_inventory import fixture, execute, NORMALIZER
    from src.ambit.controller_scheduler_inventory import LocalInventoryClient, replay_open_inventory
    from src.ambit.controller_scheduler_operation_linux import verify_controller_scheduler_operation_package
    captured, frozen, root, exchange = fixture(tmp_path)
    def interrupt(name):
        if name == stage:
            raise RuntimeError('qualification interruption')
    client = qualification.BarrierInventory(LocalInventoryClient(frozen.run_id, exchange), interrupt)
    with pytest.raises(RuntimeError, match='qualification interruption'):
        execute(tmp_path, frozen, client)
    entries = replay_open_inventory(store=captured, root=root)
    assert len(entries) == 1 and entries[0]['completion'] is None
    assert not (root / 'attempt-000001/complete.json').exists()
    if stage == 'command':
        assert not (tmp_path / 'operation').exists()
        assert not (tmp_path / 'operation.partial').exists()
    else:
        # A genuine final gateway result can exist while the trusted inventory
        # still correctly reports no acknowledged completion.
        result = verify_controller_scheduler_operation_package(tmp_path / 'operation', normalizer_path=NORMALIZER)
        assert result.observation.exit_code == 0
        assert not (root / 'attempt-000001/gateway').exists()


def test_playbook_stages_real_scheduler_and_runs_inventory_suite_with_independent_replay():
    path = Path(__file__).resolve().parents[2] / 'deploy/ansible/controller_capture_qualification_v01.yml'
    play = yaml.safe_load(path.read_text())[0]
    assert play['vars']['ambit_controller_qualifier_cell_counts']['inventory'] == 4
    assert play['vars']['ambit_controller_qualifier_modules']['inventory'].endswith('controller_scheduler_inventory_qualification')
    tasks = {t['name']: t for t in play['tasks']}
    install = tasks['Install immutable scheduler query executable']['ansible.builtin.copy']
    assert install['mode'] == '0555' and install['owner'] == 'root' and install['force'] is False
    checks = tasks['Require demonstrated scheduler inventory boundaries']['ansible.builtin.assert']['that']
    assert any('registered_attempt_count' in c for c in checks)
    assert any('pending_attempt_count' in c for c in checks)
    assert any('all_scheduler_access_covered == false' in c for c in checks)
    names = list(tasks)
    assert names.index('Install immutable scheduler query executable') < names.index('Freeze qualification configuration before any controller starts')


def test_inventory_report_satisfies_every_shared_playbook_assertion_field():
    path = Path(__file__).resolve().parents[2] / 'deploy/ansible/controller_capture_qualification_v01.yml'
    play = yaml.safe_load(path.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] == 'Require exact scoped qualification replay')
    required = set(re.findall(r'ambit_controller_qualifier_verified\.([a-z_]+)',
                             '\n'.join(task['ansible.builtin.assert']['that'])))
    config = inventory_configuration()
    cells = [{'case': case} for case in qualification.CASES]
    report = qualification._report(config, cells, {'rejected': True})
    assert required <= report.keys(), 'producer omitted a field required by its shared consumer'
    assert report['status'] == play['vars']['ambit_controller_qualifier_statuses']['inventory']
    assert len(report['cells']) == play['vars']['ambit_controller_qualifier_cell_counts']['inventory']
    assert report['isolated_receiver'] is True
    assert report['scientific_measurement'] is False
    assert report['full_workflow_qualified'] is False
    assert report['slurm_submissions'] == 0


@pytest.mark.parametrize('foreign_root', [False, True])
def test_replay_rejects_foreign_capture_roots_before_claiming_receiver_isolation(foreign_root):
    config = inventory_configuration()
    root = qualification.base._OUTPUT / config['qualification_id']
    captured = qualification.base._capture_root(config)
    store = SimpleNamespace(root=captured if foreign_root else captured.parent / 'foreign-capture')
    with pytest.raises(ValueError, match='campaign inventory'):
        qualification._replay(config, store, root.parent / 'foreign-campaign' if foreign_root else root)
