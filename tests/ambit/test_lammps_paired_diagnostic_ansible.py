"""Deployment regressions for the observed old-runtime registration failure."""
from pathlib import Path
from types import SimpleNamespace
import ast

import pytest
import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / 'deploy/ansible/lammps_paired_diagnostic_v01.yml'


def test_registration_capability_is_checked_before_any_pair_mutation():
    play = yaml.safe_load(PLAYBOOK.read_text())[0]
    tasks = play['tasks']
    gate = next(i for i, task in enumerate(tasks)
                if task['name'] == 'Require variable-topology registration before any staging')
    probe = next(task for task in tasks[:gate]
                 if task.get('register') == 'pair_registration_help')
    assert probe['ansible.builtin.command']['argv'] == [
        '{{ pair_registration }}', 'register-run', '--help']
    assert probe['changed_when'] is False
    assert probe['delegate_to'] == 'white-lion-login'
    assert probe['run_once'] is True
    assert "'--attempt-envelope' in pair_registration_help.stdout" in tasks[gate]['ansible.builtin.assert']['that']
    mutations = {'ansible.builtin.file', 'ansible.builtin.copy', 'ansible.builtin.shell'}
    assert not any(mutations & set(task) for task in tasks[:gate])
    # Verify the executable's supplied pin before running even the help probe.
    identity_gate = next(i for i, task in enumerate(tasks)
                         if task['name'] == 'Require the explicitly pinned registration executable')
    assert identity_gate < tasks.index(probe) < gate
    assert 'pair_registration_stat.stat.checksum == pair_registration_sha256' in tasks[identity_gate]['ansible.builtin.assert']['that']


def test_registration_release_is_an_explicit_input_not_the_obsolete_installed_default():
    variables = yaml.safe_load(PLAYBOOK.read_text())[0]['vars']
    assert variables['pair_registration'] == '{{ ambit_pair_registration }}'
    assert variables['pair_registration_sha256'] == '{{ ambit_pair_registration_sha256 }}'


@pytest.mark.parametrize('task_name', [
    'Freeze normal DNS port in a new profile without changing the original',
    'Declare environment-name credential scope without copying secrets or synthetic tokens',
])
def test_admin_control_modes_are_accepted_by_the_actual_store_reader(tmp_path, task_name):
    from tests.ambit.test_controller_capture import store
    captured, _ = store(tmp_path)
    tasks = yaml.safe_load(PLAYBOOK.read_text())[1]['tasks']
    copy = next(task['ansible.builtin.copy'] for task in tasks if task['name'] == task_name)
    control = tmp_path / 'protected-control.json'
    control.write_bytes(b'nonsecret control fixture\n')
    control.chmod(int(copy['mode'], 8))
    assert captured._read(control) == b'nonsecret control fixture\n'
    control.chmod(0o444)
    with pytest.raises(ValueError, match='unsafe controller capture source'):
        captured._read(control)


def test_zero_orchestration_exit_alone_cannot_pass_the_paired_launch_playbook():
    tasks = yaml.safe_load(PLAYBOOK.read_text())[1]['tasks']
    task = next(t for t in tasks if t['name'] == 'Require recorded program outcomes for both workflow launches')
    checks = task['ansible.builtin.assert']['that']
    assert "item.value.disposition == 'completed'" in checks
    assert "item.value.process_returncode | type_debug == 'int'" in checks
    assert not any('process_returncode == 0' in check or 'complete_capture' in check for check in checks)
    assert task['loop'] == '{{ (pair_execution.stdout | from_json).cases | dict2items }}'


def test_socket_is_prepared_and_the_real_user_status_probe_precedes_workflow_release():
    play = yaml.safe_load(PLAYBOOK.read_text())[1]
    tasks = play['tasks']
    block = next(task['block'] for task in tasks if 'block' in task)
    names = [task['name'] for task in block]
    assert names.index('Create the fresh receiver socket directory') < names.index('Check real receiver startup and both ordinary-user status routes')
    assert names.index('Check real receiver startup and both ordinary-user status routes') < names.index('Start both real policies once with bounded execution deadlines')
    socket = next(task['ansible.builtin.file'] for task in block if task['name'] == 'Create the fresh receiver socket directory')
    assert socket['mode'] == '0750' and socket['owner'] == 'root' and socket['group'] == '39200065'
    probe = next(task for task in block if task.get('register') == 'pair_receiver_preflight')
    argv = probe['ansible.builtin.command']['argv']
    code = argv[argv.index('-c') + 1]
    # This privileged native probe may inspect statuses, never start an actor.
    tree = ast.parse(code)
    strings = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert 'status' in strings and 'not-started' in strings and 'start' not in strings
    calls = [node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
    assert '_start_receiver' in calls and '_stop_receiver' in calls and '_client' in calls
    assert 'check_artifacts' in calls and '_artifacts' in calls and '_controller_cgroup' in calls
    assert 'async' not in probe and probe.get('failed_when') is not False


@pytest.mark.parametrize('permission', ['staged', '0444', '0755'])
def test_staged_archive_matches_the_real_receiver_permission_gate(tmp_path, monkeypatch, permission):
    """Exercise the existing gate; simulated root/platform is not a native test."""
    from src.ambit import controller_capture_cli as receiver
    tasks = yaml.safe_load(PLAYBOOK.read_text())[0]['tasks']
    stage = next(task for task in tasks if task['name'] == 'Protect installed source bytes')
    entry = next(item for item in stage['loop']
                 if (item['name'] if isinstance(item, dict) else item) == 'runtime')
    declared = entry['mode'] if isinstance(entry, dict) else stage['ansible.builtin.file']['mode']
    runtime = tmp_path / 'runtime'
    runtime.write_bytes(b'archive identity is a separate check')
    runtime.chmod(int(declared if permission == 'staged' else permission, 8))
    original_lstat = Path.lstat
    def owned_metadata(path, *args, **kwargs):
        value = original_lstat(path, *args, **kwargs)
        return SimpleNamespace(st_uid=0, st_mode=value.st_mode) if path == runtime else value
    monkeypatch.setattr(Path, 'lstat', owned_metadata)
    monkeypatch.setattr(receiver.sys, 'platform', 'linux')
    monkeypatch.setattr(receiver.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(receiver, 'require_pinned_runtime', lambda *args: None)
    class PassedArchiveGate(Exception):
        pass
    # Stop at the next independent gate instead of faking a qualified receiver.
    def next_gate(path):
        assert path == receiver.sys.executable
        raise PassedArchiveGate
    monkeypatch.setattr(receiver, 'Path', next_gate)
    arguments = SimpleNamespace(runtime=runtime, runtime_sha256='a' * 64)
    if permission == 'staged':
        with pytest.raises(PassedArchiveGate): receiver._configuration(arguments)
    else:
        with pytest.raises(ValueError, match='immutable root-owned archive'):
            receiver._configuration(arguments)
