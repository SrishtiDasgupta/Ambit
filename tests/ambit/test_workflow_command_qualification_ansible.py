"""Deployment-contract checks supplement the real native controls in the playbook."""
from pathlib import Path
import os
import stat
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('installed', ['', '/opt/ambit-command-qualification/old/workflow.sif'])
def test_capacity_counts_only_artifacts_that_will_be_copied(installed):
    NativeEnvironment = pytest.importorskip(
        'jinja2.nativetypes', reason='playbook expression checks require the Ansible Jinja2 dependency'
    ).NativeEnvironment
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    variables = play['vars']
    context = dict(variables, ambit_command_installed_image=installed,
                   ambit_command_root='/opt/ambit-command-qualification/fresh',
                   ambit_command_runtime='/source/runtime.pyz', ambit_command_image='/source/image.sif')
    environment = NativeEnvironment()
    copies = environment.from_string(variables['ambit_command_copy_sources']).render(context)
    assert [item['name'] for item in copies] == (['runtime.pyz'] if installed else ['runtime.pyz', 'workflow.sif'])
    assert copies[0]['source'] == '/source/runtime.pyz'
    image = environment.from_string(variables['ambit_command_effective_image']).render(context)
    assert image == (installed or '/opt/ambit-command-qualification/fresh/workflow.sif')
    capacity = next(task for task in play['tasks'] if task.get('name') ==
                    'Require staging copies plus one GiB free headroom')
    expression = capacity['ansible.builtin.assert']['that'][0]
    facts = dict(capacity={'stdout_lines': ['1200000000']},
                 sources={'results': [{'stat': {'size': 1000000}}] +
                          ([] if installed else [{'stat': {'size': 1000000000}}])})
    assert environment.from_string('{{ ' + expression + ' }}').render(facts) is bool(installed)
    profile = next(task for task in play['tasks'] if task.get('name') ==
                   'Define the exact generic command profile')
    assert profile['ansible.builtin.set_fact']['command_profile']['image'] == '{{ ambit_command_effective_image }}'
    validation = next(task for task in play['tasks'] if task.get('name') ==
                      'Independently hash installed archive image and runtime')
    assert validation['loop'][1] == {'path': '{{ ambit_command_effective_image }}',
                                  'pin': '{{ ambit_command_image_sha256 }}'}


@pytest.mark.parametrize('change,accepted', [({}, True), ({'uid': 1000}, False),
                         ({'mode': '0644'}, False), ({'islnk': True}, False),
                         ({'checksum': 'wrong'}, False), ({'exists': False}, False)])
def test_reused_image_requires_exact_immutable_software(change, accepted):
    NativeEnvironment = pytest.importorskip(
        'jinja2.nativetypes', reason='playbook expression checks require the Ansible Jinja2 dependency'
    ).NativeEnvironment
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    task = next(task for task in play['tasks'] if task.get('name') ==
                'Require protected unchanged reusable software without reusing trial data')
    metadata = dict(exists=True, uid=0, mode='0444', islnk=False, isreg=True,
                    isdir=False, checksum='pinned')
    metadata.update(change)
    context = dict(item={'item': '/opt/ambit-command-qualification/old/workflow.sif', 'stat': metadata},
                   ambit_command_installed_image='/opt/ambit-command-qualification/old/workflow.sif',
                   ambit_command_image_sha256='pinned')
    environment = NativeEnvironment()
    outcomes = [environment.from_string('{{ ' + condition + ' }}').render(context)
                for condition in task['ansible.builtin.assert']['that']]
    assert all(outcome is True for outcome in outcomes) is accepted


def _home_witness_command():
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    task = next(task for task in play['tasks'] if task.get('name') ==
                'Stage a previous-trial home witness as its owning user')
    assert task.get('become_user', play['become_user']) == 'root'
    argv = task['ansible.builtin.command']['argv']
    assert argv[:5] == ['/usr/sbin/runuser', '-u', 'user_srishti', '--', '/usr/bin/python3.10']
    assert argv[5:8] == ['-I', '-S', '-c']
    return argv[8]


@pytest.mark.skipif(os.geteuid() == 0, reason='witness must be created by a nonroot workflow user')
def test_home_witness_creation_uses_real_files_and_refuses_overwrite(tmp_path):
    script = _home_witness_command()
    witness = tmp_path / '.ambit-trial-canaries' / 'trial-one' / 'previous.txt'
    command = [sys.executable, '-I', '-S', '-c', script, str(os.geteuid()), str(witness)]
    result = subprocess.run(command, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert witness.read_bytes() == b'previous-trial-home-fixture\n'
    assert stat.S_IMODE(witness.stat().st_mode) == 0o600
    assert stat.S_IMODE(witness.parent.stat().st_mode) == 0o700
    witness.write_bytes(b'existing-evidence')
    assert subprocess.run(command, capture_output=True).returncode != 0
    assert witness.read_bytes() == b'existing-evidence'


@pytest.mark.skipif(os.geteuid() == 0, reason='witness must be created by a nonroot workflow user')
def test_home_witness_refuses_symlink_parent(tmp_path):
    script = _home_witness_command()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (tmp_path / '.ambit-trial-canaries').symlink_to(outside, target_is_directory=True)
    witness = tmp_path / '.ambit-trial-canaries' / 'trial-one' / 'previous.txt'
    result = subprocess.run([sys.executable, '-I', '-S', '-c', script,
                             str(os.geteuid()), str(witness)], capture_output=True)
    assert result.returncode != 0
    assert list(outside.iterdir()) == []


def test_command_qualification_is_single_node_and_runs_as_workflow_user():
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    assert play['hosts'] == 'compute'
    text = (ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text()
    assert "ansible_play_hosts_all == ['white-lion-node3']" in text
    assert "become_user: user_srishti" in text
    assert 'src.ambit.workflow_command_cli' in text
    assert 'full_workflow_qualified: false' in text
    assert 'scientific_measurement: false' in text


def test_async_module_stays_root_owned_and_drops_identity_before_workflow_code():
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    block = next(task['block'] for task in play['tasks'] if 'block' in task)
    launch = next(task for task in block if task.get('register') == 'command_results')
    assert play['become'] is True and play['become_user'] == 'root'
    assert launch['become_user'] == 'root'
    argv = launch['ansible.builtin.command']['argv']
    assert argv[:5] == ['/usr/sbin/runuser', '-u', 'user_srishti', '--', '/usr/bin/python3.10']
    assert argv[5:8] == ['-I', '-S', '-c']
    assert 'os.geteuid() != expected_uid or expected_uid == 0' in argv[8]
    assert argv[8].index('os.geteuid()') < argv[8].index('runpy.run_module')
    assert launch['async'] == 120 and launch['poll'] == 2
    text = (ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text()
    assert 'allow_world_readable_tmpfiles' not in text
    assert 'world_readable_temp' not in text
    assert 'launch_helpers' in text


def test_native_cases_include_positive_failure_escape_and_lifecycle_controls():
    play = yaml.safe_load((ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text())[0]
    cases = play['vars']['ambit_command_cases']
    assert [case['id'] for case in cases] == [
        'author-script', 'edit-script', 'nonzero-exit', 'protected-write',
        'symlink-write', 'host-alias', 'cross-run', 'environment-injection',
        'output-limit', 'timeout-descendant',
    ]
    assert cases[0]['stdin'] != cases[1]['stdin']
    assert cases[2]['returncode'] == 7
    assert cases[-2]['reason'] == 'output-limit'
    assert cases[-1]['reason'] == 'timeout'
    assert 'setsid' in cases[-1]['program']
    text = (ROOT / 'deploy/ansible/workflow_command_qualification_v01.yml').read_text()
    assert 'heartbeat_before.stat.size | int > 0' in text
    assert 'heartbeat_after.stat.mtime == heartbeat_before.stat.mtime' in text
    assert 'not child_completion.stat.exists' in text
    assert 'receipt.request_sha256 == request_stats.results[command_case_index].stat.checksum' in text
    assert 'Protected fixture bytes must remain unchanged' in text
    assert 'refuse reuse' in text
    assert 'always:' in text  # failed cells also retain execution receipts
