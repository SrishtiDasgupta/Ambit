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


def test_previous_manifest_uses_its_own_pinned_runtime(monkeypatch, tmp_path):
    prior = release()
    root = tmp_path / prior['release_id']
    payload = b'authenticated previous release fixture'
    pin = hashlib.sha256(payload).hexdigest()
    prior['artifacts']['runtime.pyz'] = pin
    seen = []
    def read_runtime(path):
        assert path == root / 'runtime.pyz'
        return payload
    def launch(args, **kwargs):
        seen.append(args)
        assert args[:5] == [sys.executable, '-I', '-S', '-B', '-c']
        assert args[-2:] == [str(root / 'runtime.pyz'), str(root)]
        return json.dumps(prior).encode()
    monkeypatch.setattr(driver, 'safe_read', read_runtime)
    monkeypatch.setattr(subprocess, 'check_output', launch)
    with pytest.raises(ValueError, match='pin'):
        driver.verified_previous_release(root, '0'*64)
    assert seen == []
    assert driver.verified_previous_release(root, pin) == prior
    prior['release_id'] = '0'*64
    with pytest.raises(ValueError, match='identity'):
        driver.verified_previous_release(root, pin)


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


@pytest.mark.parametrize('schema,accepted', [
    ('ambit.slurm-observer-release/v0.1', True),
    ('ambit.slurm-observer-release/v0.2', True),
    ('ambit.slurm-observer-release/v0.3', False),
    ('foreign-release/v0.2', False),
])
def test_activation_and_upgrade_play_admit_only_supported_release_schemas(schema, accepted):
    import yaml
    from jinja2 import StrictUndefined
    from jinja2.nativetypes import NativeEnvironment
    tasks = yaml.safe_load((SOURCE.parent.parent / 'slurm_observer_session_activate_v01.yml').read_text())[0]['tasks']
    environment = NativeEnvironment(undefined=StrictUndefined)
    for name, variable in (
        ('Validate exact candidate identity and closed runtime pin', 'observer_session_release'),
        ('Require the reviewed previous activation and release identity', 'observer_session_previous_release')):
        conditions = next(task['ansible.builtin.assert']['that'] for task in tasks if task['name'] == name)
        expression = next(condition for condition in conditions if condition.startswith(variable + '.schema_version'))
        assert bool(environment.compile_expression(expression)(**{variable: {'schema_version': schema}})) is accepted


def test_activation_wait_covers_declared_continuous_startup_without_changing_legacy(tmp_path):
    import yaml
    from jinja2 import StrictUndefined
    from jinja2.nativetypes import NativeEnvironment
    from tests.ambit.test_slurm_observer_continuous_release import policy
    tasks = yaml.safe_load((SOURCE.parent.parent / 'slurm_observer_session_activate_v01.yml').read_text())[0]['tasks']
    task = next(item for item in tasks if item['name'] ==
        'Check actual six child owners native binaries and the private notice endpoint')
    environment = NativeEnvironment(undefined=StrictUndefined)
    template = environment.from_string(str(task['async']))
    assert template.render(observer_session_release=release()) == 250
    candidate = build_release({role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS},
        storage_policy=policy(tmp_path), filesystem_ring_capacity_bytes=4194304)
    plan = driver.session_plan('obs-live-startup-budget', candidate)
    assert template.render(observer_session_release=candidate) >= plan['setup_timeout_seconds'] + 30


def test_continuous_session_budget_includes_reader_and_transfer_shutdown(tmp_path):
    from tests.ambit.test_slurm_observer_continuous_release import policy
    selected = build_release({role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS},
        storage_policy=policy(tmp_path))
    plan = driver.session_plan('obs-live-continuous-control', selected)
    storage = selected['capture_profile']['storage']
    minimum = (6 * (30 + 5) + 6 * (30 + storage['worker_stop_seconds'] + 5)
        + storage['delivery_grace_seconds'] + storage['workers'] * (storage['worker_stop_seconds'] + 5))
    assert plan['stop_timeout_seconds'] >= minimum
    assert plan['setup_timeout_seconds'] >= 12 * selected['capture_profile']['readiness_timeout_seconds']
    for unit in plan['units'].values():
        assert 'KillMode=mixed\n' in unit and 'Requires=' not in unit and 'BindsTo=' not in unit
        maximum = int(next(line.split('=')[1] for line in unit.splitlines() if line.startswith('RuntimeMaxSec=')))
        assert maximum >= 7200 + plan['stop_timeout_seconds']
    assert set(plan['units']) == {'capture', 'notices'}


def test_scoped_notice_lifetime_covers_a_long_capture(tmp_path):
    from tests.ambit.test_slurm_observer_continuous_release import policy
    selected = build_release({role: hashlib.sha256(role.encode()).hexdigest() for role in ARTIFACTS},
        storage_policy=policy(tmp_path), maximum_seconds=9000, source_selection='filesystem-attribution-v1')
    plan = driver.session_plan('obs-live-heat-long', selected)
    assert '"--maximum-seconds" "9000"' in plan['units']['notices']


@pytest.mark.parametrize('floor,valid', [(None, True), ('0', True), ('123', True), ('-1', False),
                                        ('9223372036854775808', False), ('bad', False)])
def test_storage_readiness_accepts_the_delivery_stream_boundary(monkeypatch, tmp_path, floor, valid):
    payload = b'configuration bytes'
    monkeypatch.setattr(driver, 'safe_read', lambda path: payload)
    prefix = ['/usr/bin/python3.10', '-I', '-S', '-c', 'bootstrap', 'bundle']
    plan = dict(root=str(tmp_path), commands=dict(capture=prefix))
    binding = dict(schema_version='ambit.slurm-observer-capture-session/v0.4', collector_pids={})
    profile = dict(storage=dict(workers=1))
    argv = prefix + ['src.ambit.observer_delivery_worker', '--configuration',
                     str(tmp_path / 'capture' / 'storage-delivery-configuration.json'),
                     '--configuration-sha256', hashlib.sha256(payload).hexdigest(),
                     '--trusted-uid', '0', '--report', 'report', '--ready-fd', '3']
    if floor is not None:
        argv.extend(('--new-streams-after', floor))
    checkpoint = dict(schema_version='ambit.slurm-observer-capture-ready/v0.1', capture_owner_pid=42,
        binding_sha256=hashlib.sha256(driver.canonical(binding)).hexdigest(),
        profile_sha256=hashlib.sha256(driver.canonical(profile)).hexdigest(), measurement_complete=False,
        recording_readers={}, delivery_workers=[dict(pid=1 << 30, command=argv)])
    if valid:
        # A valid command proceeds to verifying the live process, which is absent here.
        with pytest.raises(FileNotFoundError):
            driver.verify_storage_ready(plan, dict(capture_profile=profile), binding, checkpoint, 42)
    else:
        with pytest.raises(ValueError, match='storage actor stream boundary|storage actor configuration'):
            driver.verify_storage_ready(plan, dict(capture_profile=profile), binding, checkpoint, 42)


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


def upgrade_releases():
    old=release()
    pins=dict(old['artifacts']);pins['runtime.pyz']=hashlib.sha256(b'updated observer').hexdigest()
    new=build_release(pins)
    return old,new


def test_upgrade_requires_the_explicit_exact_previous_release_before_switching(tmp_path):
    old,new=upgrade_releases()
    original=old['plugstack'].encode()
    plan=driver.session_plan('obs-live-upgrade',new)
    with pytest.raises(ValueError,match='unreviewed'):
        driver.require_reviewed_stack(original,plan)
    driver.require_reviewed_stack(original,plan,previous_release=old)
    path=tmp_path/'plugstack.conf';path.write_bytes(original);path.chmod(0o444)
    driver.replace_stack(path,original,plan['candidate'].encode(),trusted_uid=os.geteuid())
    assert path.read_bytes()==new['plugstack'].encode()
    # Exact saved preimage, not a reconstructed legacy/default configuration.
    driver.replace_stack(path,plan['candidate'].encode(),original,trusted_uid=os.geteuid())
    assert path.read_bytes()==original and path.stat().st_mode&0o777==0o444


@pytest.mark.parametrize('kind',['new-instead-of-old','unrelated-release','extra-line'])
def test_explicit_previous_release_does_not_allow_a_different_live_stack(kind):
    old,new=upgrade_releases();plan=driver.session_plan('obs-live-upgrade',new)
    payload=new['plugstack'].encode() if kind=='new-instead-of-old' else (
        old['plugstack'].replace(old['release_id'],'b'*64).encode() if kind=='unrelated-release'
        else (old['plugstack']+'optional /unreviewed/plugin.so\n').encode())
    with pytest.raises(ValueError,match='previous'):
        driver.require_reviewed_stack(payload,plan,previous_release=old)


def test_same_release_restart_stays_supported_without_an_upgrade():
    _,new=upgrade_releases();plan=driver.session_plan('obs-live-restart',new)
    driver.require_reviewed_stack(new['plugstack'].encode(),plan)


def test_admin_change_after_upgrade_review_is_not_overwritten(tmp_path):
    old,new=upgrade_releases();plan=driver.session_plan('obs-live-upgrade',new)
    original=old['plugstack'].encode()
    driver.require_reviewed_stack(original,plan,previous_release=old)
    path=tmp_path/'plugstack.conf';path.write_bytes(b'administrator changed this\n');path.chmod(0o444)
    with pytest.raises(ValueError,match='changed'):
        driver.replace_stack(path,original,plan['candidate'].encode(),trusted_uid=os.geteuid())
    assert path.read_bytes()==b'administrator changed this\n'


def test_previous_manifest_cannot_substitute_arbitrary_stack_bytes():
    old,new=upgrade_releases();plan=driver.session_plan('obs-live-upgrade',new)
    old['plugstack']='required /unreviewed/authorizer.so\n'
    with pytest.raises(ValueError,match='previous'):
        driver.require_reviewed_stack(old['plugstack'].encode(),plan,previous_release=old)


@pytest.mark.parametrize('change',[None,'host','session','release','failed','not-selected'])
@pytest.mark.parametrize('per_host',[False,True])
def test_upgrade_play_rejects_wrong_previous_activation_bindings(change, per_host):
    import copy
    import re
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    play=yaml.safe_load((SOURCE.parent.parent/'slurm_observer_session_activate_v01.yml').read_text())[0]
    tasks=play['tasks']
    conditions=next(t['ansible.builtin.assert']['that'] for t in tasks
                    if t['name']=='Require the reviewed previous activation and release identity')
    old,_=upgrade_releases()
    host='white-lion-node4'
    local_session='obs-live-node4' if per_host else 'obs-live-old'
    activated=dict(host=host,session_id=local_session,release_id=old['release_id'],
                   all_hosts_activated=True,activation=dict(rc=0,stdout=json.dumps({'verification':'optional-hook-selected'})))
    if change=='host': activated['host']='white-lion-node5'
    elif change=='session': activated['session_id']='obs-live-unrelated'
    elif change=='release': activated['release_id']='b'*64
    elif change=='failed': activated['activation']['rc']=65
    elif change=='not-selected': activated['activation']['stdout']=json.dumps({'verification':'prepared-not-activated'})
    environment=NativeEnvironment()
    environment.filters['from_json']=json.loads
    environment.filters['bool']=bool
    environment.tests['match']=lambda value,pattern:re.match(pattern,value) is not None
    values=dict(observer_session_previous_activation=activated,observer_session_previous_release=copy.deepcopy(old),
                observer_session_previous_session_id='obs-live-old',inventory_hostname=host,
                observer_session_previous_sessions={host:local_session,'white-lion-node5':'obs-live-node5'} if per_host else {})
    values['observer_session_host_previous_id']=environment.from_string(
        play['vars']['observer_session_host_previous_id']).render(**values)
    accepted=all(environment.compile_expression(condition)(**values) for condition in conditions)
    assert accepted==(change is None)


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


@pytest.mark.parametrize('channel', ['process', 'success'])
def test_retained_continuous_diagnostic_uses_storage_metadata_not_removed_raw_files(tmp_path, channel):
    import ast
    import yaml
    tasks = yaml.safe_load((SOURCE.parent.parent / 'slurm_observer_session_audit_v01.yml').read_text())[0]['tasks']
    script = next(argument for task in tasks
                  for argument in task.get('ansible.builtin.command', {}).get('argv', [])
                  if isinstance(argument, str) and 'def last_record(channel=channel):' in argument)
    function = next(node for node in ast.walk(ast.parse(script))
                    if isinstance(node, ast.FunctionDef) and node.name == 'last_record')
    metadata = {'stream_id': 'a' * 64, 'records_written': 10}
    namespace = dict(channel=channel, root=tmp_path,
        release={'capture_profile': {'schema_version': 'ambit.slurm-observer-capture-profile/v0.4'}},
        report={'capture_terminal': {'storage': {'streams': {channel: metadata}}}})
    exec(compile(ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[])),
                 '<retained-diagnostic>', 'exec'), namespace)
    result = namespace['last_record']()
    assert result['storage'] == metadata
    assert result['native_terminal'] == 'archived-requires-source-replay'
    assert result['semantic_replay'] == 'not-performed'
    namespace['report']['capture_terminal']['storage']['streams'].clear()
    with pytest.raises(KeyError):
        namespace['last_record']()


def test_poll100_changes_capture_owner_only(monkeypatch):
    checked = []
    monkeypatch.setattr(driver, "safe_read", lambda path: checked.append(path.name))
    from src.ambit.isc_poll100 import source_override
    monkeypatch.setattr(driver.runpy,"run_path",lambda path: {"source_override":source_override})
    baseline = driver.session_plan("obs-live-e2-baseline", release())
    tuned = driver.session_plan("obs-live-e2-p100-check", release())
    assert checked == ["isc_poll100.py", "poll100.so"]
    assert tuned["storage_prefix"] == baseline["commands"]["capture"][:6]
    assert tuned["commands"]["capture"][4].endswith("isc_poll100.py")
    assert tuned["commands"]["capture"][5] == baseline["commands"]["capture"][5]
    assert tuned["commands"]["capture"][6] == "--profile"
