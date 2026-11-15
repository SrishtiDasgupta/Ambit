"""Guard the deployment boundary exposed by the failed paired preregistration."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]


def test_update_checks_cluster_activity_and_unchanged_hook_before_installing_files():
    play = yaml.safe_load((ROOT / 'deploy/ansible/production_native_runtime_update_prepare_v01.yml').read_text())[0]
    tasks = play['tasks']
    mutation = next(i for i, task in enumerate(tasks) if 'ansible.builtin.file' in task)
    before = tasks[:mutation]
    assert any(task.get('register') == 'native_update_jobs' for task in before)
    checks = [check for task in before for check in task.get('ansible.builtin.assert', {}).get('that', [])]
    assert 'native_update_jobs.stdout | trim == ""' in checks
    assert 'native_update_wire.rc == 0' in checks
    assert any('native_update_old_profile_sha256' in check for check in checks)
    # Every external program before staging is a read-only observation.
    assert not any('ansible.builtin.shell' in task or 'ansible.builtin.systemd_service' in task for task in before)
    assert all(task.get('changed_when') is False for task in before if 'ansible.builtin.command' in task)
    assert not any('ansible.builtin.systemd_service' in task for task in tasks)


def test_only_native_runtime_files_and_a_new_profile_are_installed_by_preparation():
    play = yaml.safe_load((ROOT / 'deploy/ansible/production_native_runtime_update_prepare_v01.yml').read_text())[0]
    copies = [task['ansible.builtin.copy'] for task in play['tasks'] if 'ansible.builtin.copy' in task]
    assert copies
    assert all(copy['force'] is False for copy in copies)
    assert all(copy['owner'] == 'root' for copy in copies)
    assert not any('plugstack' in str(copy) or 'slurmd' in str(copy) for copy in copies)


@pytest.mark.parametrize('change', ['none', 'declared-pin', 'package-record', 'binary-bytes'])
def test_resolver_package_check_verifies_real_bytes_against_both_sources(tmp_path, change):
    play = yaml.safe_load((ROOT / 'deploy/ansible/production_native_runtime_update_prepare_v01.yml').read_text())[0]
    task = next(t for t in play['tasks'] if t.get('register') == 'native_update_resolver_package')
    argv = task['ansible.builtin.command']['argv']
    code = argv[argv.index('-c') + 1]
    payload = b'controlled executable fixture; never executed\n'
    binary, manifest = tmp_path / 'getent', tmp_path / 'libc-bin.md5sums'
    binary.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()
    md5 = hashlib.md5(payload).hexdigest()
    if change == 'declared-pin': expected = '0' * 64
    if change == 'package-record': md5 = '0' * 32
    if change == 'binary-bytes': binary.write_bytes(payload + b'changed')
    manifest.write_text(md5 + '  usr/bin/getent\n')
    binary.chmod(0o500)
    manifest.chmod(0o400)
    result = subprocess.run([sys.executable, '-I', '-S', '-c', code, str(binary), str(manifest), expected],
                            capture_output=True, text=True, check=False, timeout=10)
    if change == 'none':
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)['verification'] == 'declared-sha256-and-installed-package-record-match'
    else:
        assert result.returncode != 0
        assert result.stdout == ''
