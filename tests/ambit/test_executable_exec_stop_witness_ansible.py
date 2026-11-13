"""Deployment boundaries for the isolated native-witness diagnostic."""
from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / 'deploy/ansible/executable_exec_stop_diagnostic_v01.yml'


def test_native_inputs_are_pinned_and_staged_before_owned_subjects_start():
    play = yaml.safe_load(PLAYBOOK.read_text())[0]
    artifacts = play['vars']['ambit_exec_stop_native_inputs']
    assert {item['name'] for item in artifacts} == {'successful-exec', 'successful-exec-bpf', 'cgroup-probe'}
    assert all(len(item['sha256']) == 64 and item['source'].startswith('/nfshome/') for item in artifacts)
    tasks = play['tasks']
    inspect = next(t for t in tasks if t.get('register') == 'native_sources')
    assert inspect['become_user'] == 'user_srishti'
    assert inspect['ansible.builtin.stat']['follow'] is False
    checks = next(t for t in tasks if t.get('loop') == '{{ native_sources.results }}')['ansible.builtin.assert']['that']
    assert "item.stat.checksum | default('') == item.item.sha256" in checks
    stage = next(t for t in tasks if t['name'] == 'Stage immutable independent native inputs')
    assert stage['ansible.builtin.copy']['force'] is False
    assert stage['ansible.builtin.copy']['owner'] == 'root'
    run = next(t for t in tasks if t.get('register') == 'diagnostic')
    assert tasks.index(stage) < tasks.index(run)
    argv = run['ansible.builtin.command']['argv']
    for item in artifacts:
        assert '--' + item['name'] in argv and '--' + item['name'] + '-sha256' in argv
    assert run['async'] <= 900


def test_replay_is_a_separate_pinned_read_only_process_and_inconclusive_results_survive():
    play = yaml.safe_load(PLAYBOOK.read_text())[0]
    assert play['hosts'] == 'login'
    tasks = play['tasks']
    replay = next(t for t in tasks if t.get('register') == 'witness_replay')
    argv = replay['ansible.builtin.command']['argv']
    assert 'verify' in argv and '--manifest-sha256' in argv
    assert '{{ witness_manifest.stat.checksum }}' in argv
    assert '{{ ambit_exec_stop_runtime_sha256 }}' in argv
    assert replay['changed_when'] is False
    assert replay['failed_when'] == 'witness_replay.rc not in [0, 2]'
    result = tasks[-1]['ansible.builtin.debug']['msg']
    assert result['full_workflow_qualified'] is False and result['mechanism_feasible'] is None
    assert 'replay_rc' in result
