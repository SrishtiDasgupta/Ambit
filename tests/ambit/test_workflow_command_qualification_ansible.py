"""Deployment-contract checks supplement the real native controls in the playbook."""
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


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
