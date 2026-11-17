"""Operator session controls, independent of any workflow or task contract."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time

import pytest

from src.ambit.slurm_observer_release import ARTIFACTS, build_release


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/slurm_observer_session_v01.py'
SPEC = importlib.util.spec_from_file_location('observer_session_driver', SOURCE)
driver = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(driver)


def release():
    return build_release({role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS})


def test_services_own_only_recorders_and_cannot_depend_on_or_cancel_work():
    plan = driver.session_plan('obs-live-20261117-001', release())
    assert set(plan['units']) == {'capture', 'notices'}
    for role, unit in plan['units'].items():
        assert 'Restart=no\n' in unit
        assert 'RuntimeMaxSec=' in unit and 'KillMode=mixed\n' in unit
        assert 'TimeoutStopSec=240\n' in unit
        assert not any(word in unit for word in ('Requires=', 'BindsTo=', 'PartOf=', 'scancel', 'srun', 'sbatch', 'register-rank'))
        assert plan['commands'][role][0:3] == ['/usr/bin/python3.10', '-I', '-S']
        # Our deliberately restricted double-quoted argv encoding must preserve
        # the inline Python bootstrap as one argument, including its quotes.
        line = next(line for line in unit.splitlines() if line.startswith('ExecStart='))
        assert shlex.split(line.partition('=')[2]) == plan['commands'][role]
    capture = plan['commands']['capture']
    assert '--profile' in capture and '--session-id' in capture
    assert '--task-pid' not in capture and '--run-id' not in capture
    assert plan['commands']['notices'][-1] == '7200'


@pytest.mark.parametrize('name', ['', '../other', 'a/b', 'x\nExecStart=bad', 'x%H', 'x'*50])
def test_session_identity_cannot_escape_storage_or_inject_systemd_directives(name):
    with pytest.raises(ValueError):
        driver.session_plan(name, release())


def test_each_session_has_fresh_outputs_and_no_automatic_restart():
    a = driver.session_plan('obs-live-one', release())
    b = driver.session_plan('obs-live-two', release())
    assert set(a['unit_names'].values()).isdisjoint(b['unit_names'].values())
    assert a['root'] != b['root']
    for plan in (a, b):
        assert plan['root'] in plan['units']['capture']
        assert plan['root'] in plan['units']['notices']
        assert 'Restart=always' not in ''.join(plan['units'].values())


@pytest.mark.parametrize('suffix', ['x', 'x' * 36])
def test_supported_id_extremes_do_not_change_or_overflow_the_fixed_socket(suffix):
    plan = driver.session_plan('obs-live-' + suffix, release())
    notice = plan['commands']['notices']
    endpoint = notice[notice.index('--socket') + 1]
    assert endpoint == '/run/ambit-slurm-observer/s'
    assert len(os.fsencode(endpoint)) < 108
    assert all(len(name.encode()) < 255 for name in plan['unit_names'].values())


def test_stack_switch_compares_real_bytes_and_preserves_mode(tmp_path):
    path = tmp_path / 'plugstack.conf'
    path.write_bytes(b'original\n'); path.chmod(0o444)
    owner = os.geteuid()
    driver.replace_stack(path, b'original\n', b'optional observer\n', trusted_uid=owner)
    assert path.read_bytes() == b'optional observer\n'
    assert path.stat().st_mode & 0o777 == 0o444
    driver.replace_stack(path, b'optional observer\n', b'original\n', trusted_uid=owner)
    assert path.read_bytes() == b'original\n'


def test_unrelated_admin_change_is_not_overwritten_and_no_temporary_file_remains(tmp_path):
    path = tmp_path / 'plugstack.conf'
    path.write_bytes(b'new administrator bytes\n'); path.chmod(0o444)
    with pytest.raises(ValueError, match='changed'):
        driver.replace_stack(path, b'old bytes\n', b'candidate\n', trusted_uid=os.geteuid())
    assert path.read_bytes() == b'new administrator bytes\n'
    assert [p.name for p in tmp_path.iterdir()] == ['plugstack.conf']


def test_symlink_stack_is_never_followed(tmp_path):
    real = tmp_path / 'real'; real.write_bytes(b'old\n'); real.chmod(0o444)
    alias = tmp_path / 'plugstack.conf'; alias.symlink_to(real)
    with pytest.raises((OSError, ValueError)):
        driver.replace_stack(alias, b'old\n', b'new\n', trusted_uid=os.geteuid())
    assert real.read_bytes() == b'old\n'


def test_failed_service_cannot_be_reported_ready():
    with pytest.raises(ValueError, match='not active'):
        driver.require_active({'ActiveState': 'failed', 'MainPID': '123'})
    with pytest.raises(ValueError):
        driver.require_active({'ActiveState': 'active', 'MainPID': '0'})


def test_control_launches_use_an_explicit_accessible_directory_before_changing_user():
    import yaml
    playbook = SOURCE.parent.parent / 'slurm_observer_installed_continuation_v01.yml'
    tasks = yaml.safe_load(playbook.read_text())[0]['tasks']
    launches = [task for task in tasks if
        '/usr/bin/srun' in str(task.get('ansible.builtin.shell', '')) or
        '/usr/bin/srun' in task.get('ansible.builtin.command', {}).get('argv', [])]
    assert len(launches) == 2
    for task in launches:
        assert task.get('args', {}).get('chdir', task.get('ansible.builtin.command', {}).get('chdir')) == '/'


def test_generated_first_stop_signal_leaves_children_for_their_owner_to_close(tmp_path):
    # Exercise real signals/processes using the generated unit's first-phase
    # policy. This models documented systemd signal delivery, not systemd itself;
    # the native service control must still qualify the installed behavior.
    program = tmp_path / 'owner.py'
    program.write_text('''import os,signal,subprocess,sys,time
from pathlib import Path
root=Path(sys.argv[1]); stopped=False
def stop(*_):
    global stopped
    stopped=True
signal.signal(signal.SIGTERM,stop)
if len(sys.argv)==3:
    name=sys.argv[2]
    (root/(name+'-ready')).touch()
    while not stopped: time.sleep(.01)
    (root/(name+'-stopped')).write_text('ordered' if (root/(name+'-requested')).exists() else 'premature')
else:
    children=[subprocess.Popen([sys.executable,__file__,str(root),name]) for name in ('first','last')]
    while not all((root/(name+'-ready')).exists() for name in ('first','last')): time.sleep(.01)
    (root/'ready').touch()
    while not stopped: time.sleep(.01)
    (root/'owner-stopping').touch()
    while not (root/'release-owner').exists(): time.sleep(.01)
    for name,child in zip(('first','last'),children):
        (root/(name+'-requested')).touch()
        child.terminate(); child.wait(timeout=5)
''')
    owner = subprocess.Popen([sys.executable, str(program), str(tmp_path)], start_new_session=True)
    def wait(path):
        deadline = time.monotonic() + 10
        while not path.exists():
            assert owner.poll() is None, 'owned fixture exited unexpectedly'
            assert time.monotonic() < deadline, 'owned fixture timed out'
            time.sleep(.01)
    try:
        wait(tmp_path / 'ready')
        unit = driver.session_plan('obs-live-signals', release())['units']['capture']
        mode = next(line.partition('=')[2] for line in unit.splitlines() if line.startswith('KillMode='))
        if mode == 'mixed':
            owner.send_signal(signal.SIGTERM)
        elif mode == 'control-group':
            os.killpg(owner.pid, signal.SIGTERM)
        else:
            pytest.fail('unsupported observer signal policy')
        wait(tmp_path / 'owner-stopping')
        (tmp_path / 'release-owner').touch()
        assert owner.wait(timeout=10) == 0
        assert (tmp_path / 'first-stopped').read_text() == 'ordered'
        assert (tmp_path / 'last-stopped').read_text() == 'ordered'
    finally:
        try:
            os.killpg(owner.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        owner.wait(timeout=5)


@pytest.mark.parametrize('session,payload,expected', [
    ('obs-live-20261117-001', {}, '7dfb41e3b42f897c1f80ed27e4deafcdc75c0d17b802e9eadb330df936ed3d4e'),
    ('obs-live-20261117-002', {'operator_driver_sha256': 'a' * 64}, 'a' * 64),
    ('obs-live-20261117-002', {}, ''),
])
def test_retained_audit_uses_the_activated_driver_pin_not_editable_mac_source(session, payload, expected):
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    playbook = SOURCE.parent.parent / 'slurm_observer_session_audit_v01.yml'
    tasks = yaml.safe_load(playbook.read_text())[0]['tasks']
    template = next(task['ansible.builtin.set_fact']['observer_audit_driver_pin']
                    for task in tasks if 'observer_audit_driver_pin' in task.get('ansible.builtin.set_fact', {}))
    environment = NativeEnvironment()
    environment.filters['from_json'] = json.loads
    assert environment.from_string(template).render(
        observer_audit_activation={'prepare': {'stdout': json.dumps(payload)}},
        observer_audit_session_id=session) == expected
