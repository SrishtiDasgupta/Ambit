"""Guard the feasibility inventory against accidentally becoming an experiment."""
from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / 'deploy/ansible/executable_identity_feasibility_preflight_v01.yml'


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding='utf-8'))[0]


def test_remote_actions_are_bounded_reads_and_never_load_or_attach_a_probe():
    value = play()
    assert value['hosts'] == 'login' and value['gather_facts'] is False
    allowed_modules = {'assert', 'stat', 'command', 'copy', 'debug'}
    allowed_commands = {'/usr/bin/uname', '/usr/bin/head', '/usr/bin/grep', '/usr/sbin/getcap'}
    for task in value['tasks']:
        modules = [key for key in task if key.startswith('ansible.builtin.')]
        assert len(modules) == 1
        kind = modules[0].split('.')[-1]
        assert kind in allowed_modules
        if kind == 'command':
            argv = task[modules[0]]['argv']
            assert argv[:3] == ['/usr/bin/timeout', '--kill-after=2', '5']
            assert argv[3] in allowed_commands
            assert task['changed_when'] is False
            assert task['register']
        if kind == 'copy':
            assert task['delegate_to'] == 'localhost' and task['become'] is False
            assert task[modules[0]]['force'] is False
            assert task[modules[0]]['mode'] == '0600'


def test_unavailable_optional_sources_remain_raw_failed_results_not_negative_claims():
    tasks = play()['tasks']
    for register in ('security_reads', 'kernel_config', 'boot_security_options', 'file_capabilities'):
        task = next(task for task in tasks if task.get('register') == register)
        assert task['failed_when'] is False
    report = next(task for task in tasks if 'ansible.builtin.copy' in task)['ansible.builtin.copy']['content']
    for result in ('security_reads.results', 'kernel_config', 'boot_security_options', 'file_capabilities'):
        assert result in report
    assert "'verification': 'diagnostic-read-only'" in report
    assert "'mechanism_feasible': none" in report
    assert "'full_workflow_qualified': false" in report
    assert "'missing_or_failed_reads': 'unknown-not-disabled'" in report


def test_report_reuse_and_wrong_host_are_rejected_before_remote_inspection():
    tasks = play()['tasks']
    guards = [(index, task['ansible.builtin.assert']['that']) for index, task in enumerate(tasks)
              if 'ansible.builtin.assert' in task]
    first_command = next(index for index, task in enumerate(tasks) if 'ansible.builtin.command' in task)
    assert any(index < first_command and "ansible_play_hosts_all == ['white-lion-login']" in checks
               for index, checks in guards)
    assert any(index < first_command and 'not local_report.stat.exists' in checks for index, checks in guards)
    # No controller-selected command or arbitrary path is executed remotely.
    for task in tasks:
        command = task.get('ansible.builtin.command', {})
        if 'argv' in command:
            assert not any('ambit_exec_feasibility_id' in str(arg) for arg in command['argv'])


def test_file_metadata_and_kernel_inputs_are_retained_without_reading_measurement_log():
    value = play()
    tasks = value['tasks']
    metadata = next(task for task in tasks if task.get('register') == 'runtime_files')
    assert metadata['ansible.builtin.stat']['follow'] is False
    assert metadata['ansible.builtin.stat']['checksum_algorithm'] == 'sha256'
    assert '/usr/libexec/apptainer/bin/starter-suid' in metadata['loop']
    reads = next(task for task in tasks if task.get('register') == 'security_reads')
    assert '/sys/kernel/security/lsm' in reads['loop']
    assert '/sys/kernel/security/ima/policy' in reads['loop']
    assert reads['ansible.builtin.command']['argv'][4:6] == ['-c', '16384']
    assert 'ascii_runtime_measurements' not in PLAYBOOK.read_text(encoding='utf-8')
