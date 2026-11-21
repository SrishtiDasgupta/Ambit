import errno
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from src.ambit.noaa_oisst_tcp_restriction import validate_worker_policy
from src.ambit import noaa_oisst_tcp_restriction as restriction


def test_restriction_diagnostics_tag_cannot_submit_or_write_remote_files():
    root = Path(__file__).resolve().parents[2]
    tasks = yaml.safe_load((root / 'deploy/ansible/noaa_oisst_restricted_staged_v01.yml').read_text())[0]['tasks']
    diagnostics = [task for task in tasks if set(task.get('tags', ())) & {'always', 'oisst_diagnose'}]
    assert len(diagnostics) == 4
    commands = [task['ansible.builtin.command'] for task in diagnostics if 'ansible.builtin.command' in task]
    assert len(commands) == 1 and commands[0]['argv'][-1] == '{{ oisst_output }}'
    assert 'open(\'rb\')' in commands[0]['argv'][2] and '/usr/bin/sacct' in commands[0]['argv'][2]
    assert '/usr/bin/sbatch' not in str(diagnostics)
    assert all(task['delegate_to'] == 'localhost' for task in diagnostics if 'ansible.builtin.copy' in task)


def test_policy_proof_binds_restriction_to_the_scientific_worker():
    policy = {
        'before': {'Seccomp': 0, 'Seccomp_filters': 0, 'NoNewPrivs': 0},
        'after': {'Seccomp': 2, 'Seccomp_filters': 1, 'NoNewPrivs': 1},
        'inherited_ip_stream_sockets': 0,
        'worker': {'host': 'node', 'boot_id': 'linux-boot', 'pid': 123, 'start_ticks': 1234,
                   'observed_boottime_ns': 10},
        'rank': 1, 'job_id': '14720', 'step_id': '0',
        'probe_ipv4': '205.167.25.171',
        'denials': {'ipv4_stream': errno.EPERM, 'ipv6_stream': errno.EPERM, 'noaa_https': errno.EPERM},
        'local_unix_stream_available': True,
    }
    worker = {'rank': 1, 'job_id': '14720', 'step_id': '0',
              'process_begin': {**policy['worker'], 'observed_boottime_ns': 11}}
    validate_worker_policy(policy, worker, '205.167.25.171')
    with pytest.raises(ValueError, match='scientific worker'):
        validate_worker_policy(policy, {**worker, 'process_begin': {**worker['process_begin'], 'pid': 124}},
                               '205.167.25.171')
    with pytest.raises(ValueError, match='denial controls'):
        validate_worker_policy({**policy, 'denials': {}}, worker, '205.167.25.171')


def test_allowed_profile_rejects_a_policy_that_changed_or_failed_its_tcp_probe():
    probe = '205.167.25.171'
    status = {'Seccomp': 2, 'NoNewPrivs': 0, 'Seccomp_filters': 1}
    policy = dict(policy='ambit.noaa-worker-tcp-allowed/v1', before=status, after=status,
                  probe_ipv4=probe, inherited_ip_stream_sockets=0, local_unix_stream_available=True,
                  tcp_checks={'ipv4_stream': 0, 'ipv6_stream': 0, 'noaa_https': 0})
    restriction.validate_allowed_tcp(policy, probe)
    with pytest.raises(ValueError, match='TCP checks'):
        restriction.validate_allowed_tcp({**policy, 'tcp_checks': {'ipv4_stream': errno.EPERM}}, probe)
    with pytest.raises(ValueError, match='TCP checks'):
        restriction.validate_allowed_tcp({**policy, 'after': {**status, 'Seccomp_filters': 2}}, probe)


def test_restricted_verdict_requires_all_ranks_and_matching_science(tmp_path, monkeypatch):
    baseline = tmp_path / 'retained/staged'
    baseline.mkdir(parents=True)
    output = tmp_path / 'output'
    output.mkdir()
    days = [dict(date=f'2023-05-0{rank+1}', sha256='a' * 64, valid_cells=20, mean_anomaly_c=0.5)
            for rank in range(8)]
    (baseline / 'validation.json').write_text(json.dumps(dict(scientific_result='pass', route='staged', job_id='42', days=days)))

    def simulated_validation(manifest, reference, directory, route, count, *, expected_hosts, expected_job):
        assert manifest == baseline.parent / 'frozen/manifest.json'
        assert reference == baseline.parent / 'frozen/reference.json'
        assert (directory, route, count, expected_hosts, expected_job) == (output, 'staged', 8, 4, '43')
        return {'days': days}

    def write_json(path, value):
        with path.open('x') as stream:
            json.dump(value, stream)

    monkeypatch.setattr(restriction.runpy, 'run_path', lambda path: {'validate': simulated_validation, 'write_json': write_json})
    for rank in range(8):
        identity = dict(host=f'node{rank // 2}', boot_id=f'boot{rank // 2}', pid=100 + rank,
                        start_ticks=10, observed_boottime_ns=11)
        scheduler = dict(rank=rank, job_id='43', step_id='0')
        write_json(output / f'worker-{rank}.json', {**scheduler, 'process_begin': identity})
        write_json(output / f'policy-{rank}.json', {**scheduler,
            'policy': 'ambit.noaa-worker-no-ip-stream/v1',
            'worker': {**identity, 'observed_boottime_ns': 10},
            'before': {'Seccomp': 0, 'Seccomp_filters': 0, 'NoNewPrivs': 0},
            'after': {'Seccomp': 2, 'Seccomp_filters': 1, 'NoNewPrivs': 1},
            'inherited_ip_stream_sockets': 0,
            'probe_ipv4': '205.167.25.171',
            'denials': {'ipv4_stream': errno.EPERM, 'ipv6_stream': errno.EPERM, 'noaa_https': errno.EPERM},
            'local_unix_stream_available': True,
        })
    result = restriction.validate_run(baseline.parent, output, '205.167.25.171', '43')
    assert result['exact_baseline_match'] and len(result['workers']) == 8
    days[0]['mean_anomaly_c'] = 0.6
    with pytest.raises(ValueError, match='retained staged route'):
        restriction.validate_run(baseline.parent, output, '205.167.25.171', '43')


def test_launcher_child_has_piped_output_and_no_extra_inherited_fd(tmp_path, monkeypatch):
    entry = tmp_path / 'child.py'
    entry.write_text('''import os
import stat
import sys

try:
    os.fstat(int(os.environ['AMBIT_TEST_PARENT_FD']))
except OSError:
    pass
else:
    raise RuntimeError('child inherited parent descriptor')
assert not sys.stdin.read()
assert stat.S_ISFIFO(os.fstat(1).st_mode)
assert stat.S_ISFIFO(os.fstat(2).st_mode)
assert sys.argv[1] == 'worker'
''')
    descriptor, write_end = os.pipe()
    try:
        os.set_inheritable(descriptor, True)
        monkeypatch.setenv('AMBIT_TEST_PARENT_FD', str(descriptor))
        monkeypatch.setattr(restriction, '__file__', str(entry))
        assert restriction.launch_worker(tmp_path, tmp_path, '205.167.25.171') == 0
        assert os.get_inheritable(descriptor)
    finally:
        os.close(descriptor)
        os.close(write_end)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux seccomp is required')
def test_kernel_filter_allows_local_unix_and_denies_new_ip_streams():
    code = ('from src.ambit.noaa_oisst_tcp_restriction import verify_in_worker;'
            'import json; print(json.dumps(verify_in_worker("205.167.25.171")))')
    result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True)
    witness = json.loads(result.stdout)
    assert witness['denials'] == {'ipv4_stream': errno.EPERM, 'ipv6_stream': errno.EPERM, 'noaa_https': errno.EPERM}
    assert witness['after']['Seccomp_filters'] == witness['before']['Seccomp_filters'] + 1
    assert witness['local_unix_stream_available']
