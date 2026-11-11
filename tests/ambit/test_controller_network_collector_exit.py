from copy import deepcopy

import pytest

from src.ambit.controller_network_collector_exit import validate_exit_proof, EXIT_CASES
from src.ambit.network_dynamic_runtime import ROLES


def proof():
    return dict(schema_version='ambit.controller-network-collector-exit/v0.1',
                run_id='run', role='dns', receiver_pid=999, subjects={role: {} for role in ROLES},
                worker={}, signal=9, pidfd_signalling=True, signal_boottime_ns=100,
                completed_boottime_ns=200, collector_exits={role: True for role in ROLES},
                worker_exited=True, cgroup_populated_after=False, receiver_alive=True,
                launch_disposition='launch-failed')


def test_exit_proof_requires_all_owned_collectors_and_worker_to_exit():
    validate_exit_proof(proof(), run_id='run', role='dns')
    assert set(EXIT_CASES.values()) == set(ROLES)


@pytest.mark.parametrize('key,value', [
    ('worker_exited', False), ('receiver_alive', False), ('cgroup_populated_after', True),
    ('pidfd_signalling', False), ('signal', 15), ('signal', True),
    ('completed_boottime_ns', 99), ('signal_boottime_ns', True),
    ('completed_boottime_ns', 60000000101),
    ('launch_disposition', 'completed'), ('run_id', 'other'), ('role', 'other')])
def test_exit_proof_rejects_incomplete_or_substituted_observation(key, value):
    evidence = proof(); evidence[key] = value
    with pytest.raises(ValueError): validate_exit_proof(evidence, run_id='run', role='dns')


def test_exit_proof_rejects_missing_or_surviving_producer():
    for key in ('subjects', 'collector_exits'):
        evidence = deepcopy(proof()); del evidence[key]['dns']
        with pytest.raises(ValueError): validate_exit_proof(evidence, run_id='run', role='dns')
    evidence = proof(); evidence['collector_exits']['dns'] = False
    with pytest.raises(ValueError): validate_exit_proof(evidence, run_id='run', role='dns')


@pytest.mark.parametrize('case,role', EXIT_CASES.items())
def test_exit_contract_keeps_worker_held_at_first_proposal(case, role):
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_capture_fault_qualification import fault_contract, _verify_requests, base
    assert fault_contract(case)['injection'] == 'kill-' + role + '-collector'
    assert fault_contract(case)['iterations'] == 0
    first = {'request': {'stage': 'prepare', 'kind': 'begin-tool',
                        'payload_sha256': base._sha(_canonical({'action': 'await-injection'}))}}
    _verify_requests(case, [first])
    with pytest.raises(ValueError, match='coverage'):
        _verify_requests(case, [first, first])


def retained_exit(tmp_path, monkeypatch, role='dns'):
    import hashlib
    from dataclasses import replace
    from types import SimpleNamespace
    from src.ambit.controller_capture import _canonical
    from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record, encode_network_sensor_record
    from tests.ambit.test_controller_network_capture import fixture
    from tests.ambit.test_controller_capture import subject
    from tests.ambit.test_controller_capture_fault_controls import collector

    directory = tmp_path / 'cell'
    output = directory / 'launch'
    output.mkdir(parents=True, mode=0o700)
    module, options, backend, binding = fixture(output, monkeypatch)
    session = module.activate_controller_network_capture(**options, system=backend)
    session.abort('controller launch interrupted before network evidence finalization')
    store, run_id = options['store'], options['run_id']
    evidence = {**proof(), 'run_id': run_id, 'role': role}
    for index, name in enumerate(ROLES):
        path = session.root / 'native' / name / 'context.jsonl'
        context = replace(decode_network_sensor_record(path.read_bytes()), collector_pid=4321 + index)
        path.chmod(0o600)
        path.write_bytes(encode_network_sensor_record(context))
        path.chmod(0o400)
        observed = replace(collector(), proc_stat=collector().proc_stat.replace(b'4321', str(context.collector_pid).encode()),
            proc_status=collector().proc_status.replace(b'4321', str(context.collector_pid).encode()),
            source_host=context.node_name, boot_id=context.boot_id)
        evidence['subjects'][name] = observed.document()
    worker = replace(subject(), source_host=context.node_name, boot_id=context.boot_id)
    evidence['worker'] = worker.document()
    state = SimpleNamespace(subject=worker, enrollment={'observed_monotonic_ns': 50})
    store._load = lambda run: (state, [{'observed_monotonic_ns': 60}])
    store._write = lambda path, payload: path.write_bytes(payload)
    (directory / 'collector-exit.json').write_bytes(_canonical(evidence))
    # Abrupt death need not leave a terminal. Preserve that absence.
    (session.root / 'native' / role / 'terminal.json').unlink()
    for channel in ('process', 'filesystem', 'executable'):
        native = output / (channel + '-capture') / 'native'
        native.mkdir(parents=True, mode=0o700)
        prefix = ('ambit.trusted-executable-authority-failure' if channel == 'executable'
                  else 'ambit.' + channel + '-channel-runtime-failure')
        payload = _canonical({'schema_version': prefix + '/v0.1', 'run_id': run_id, 'failure_code': 'runtime-aborted'})
        (native / 'runtime-failure.json').write_bytes(payload)
        (native / 'runtime-failure-manifest.json').write_bytes(_canonical({
            'schema_version': prefix + '-manifest/v0.1', 'run_id': run_id,
            'files': [{'name': 'runtime-failure.json', 'size_bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}]}))
    for path in directory.rglob('*'):
        path.chmod(0o700 if path.is_dir() else 0o600)
    return store, directory, run_id, evidence


@pytest.mark.parametrize('role', ROLES)
def test_replay_accepts_aborted_prefix_without_inventing_terminal(tmp_path, monkeypatch, role):
    from src.ambit.controller_network_collector_exit import verify_exit
    store, directory, run_id, _ = retained_exit(tmp_path, monkeypatch, role)
    before = {str(p): p.read_bytes() for p in directory.rglob('*') if p.is_file()}
    result = verify_exit(store, directory, run_id, role)
    assert result['network_collector_exit_qualified'] is True
    assert result['full_workflow_qualified'] is False
    assert {str(p): p.read_bytes() for p in directory.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize('change', ['worker-digest', 'producer-parent', 'success-marker', 'unknown-file', 'abort-bytes'])
def test_replay_rejects_resealed_substitution_or_false_success(tmp_path, monkeypatch, change):
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_network_collector_exit import verify_exit
    store, directory, run_id, evidence = retained_exit(tmp_path, monkeypatch)
    if change == 'worker-digest':
        evidence['worker']['executable_sha256'] = 'b' * 64
    elif change == 'producer-parent':
        encoded = evidence['subjects']['dns']['proc_stat_hex']
        evidence['subjects']['dns']['proc_stat_hex'] = bytes.fromhex(encoded).replace(b'999', b'998').hex()
    elif change == 'success-marker':
        (directory / 'launch/network-capture/SHA256SUMS').write_bytes(b'false-success\n')
    elif change == 'unknown-file':
        (directory / 'launch/network-capture/native/dns/unbound.raw').write_bytes(b'unbound\n')
    else:
        (directory / 'launch/filesystem-capture/native/runtime-failure.json').write_bytes(b'{}\n')
    (directory / 'collector-exit.json').write_bytes(_canonical(evidence))
    with pytest.raises(ValueError):
        verify_exit(store, directory, run_id, 'dns')


@pytest.mark.parametrize('role', ROLES)
@pytest.mark.parametrize('disposition', ['launch-failed', 'completed'])
def test_injection_signals_only_selected_pinned_collector_and_closes_all_handles(tmp_path, monkeypatch, role, disposition):
    from types import SimpleNamespace
    from src.ambit import controller_network_collector_exit as module
    from src.ambit.controller_capture import _subject
    store, directory, run_id, evidence = retained_exit(tmp_path, monkeypatch, role)
    (directory / 'collector-exit.json').unlink()
    signals, closed, scope_checks = [], [], []
    subjects = [_subject(value) for value in evidence['subjects'].values()] + [_subject(evidence['worker'])]
    def pin(pid):
        observed = next(value for value in subjects if value.pid == pid)
        return SimpleNamespace(subject=observed, send=lambda number: signals.append((pid, number)),
                               exited=lambda: True, close=lambda: closed.append(pid))
    def population(path, identity):
        scope_checks.append((path, identity))
        return len(scope_checks) == 1
    times = iter([100, 200])
    monkeypatch.setattr(module.PinnedProcess, 'open', pin)
    monkeypatch.setattr(module, '_scope_population', population)
    monkeypatch.setattr(module, 'clock', lambda: next(times))
    monkeypatch.setattr(module.base, '_socket', lambda config: '/fixture.sock')
    monkeypatch.setattr(module.base, '_client', lambda *args: {'disposition': disposition})
    receiver = SimpleNamespace(pid=999, poll=lambda: None)
    if disposition == 'completed':
        with pytest.raises(ValueError, match='did not fail'):
            module.inject_exit({}, store, directory, receiver, run_id, role)
        assert not (directory / 'collector-exit.json').exists()
    else:
        module.inject_exit({}, store, directory, receiver, run_id, role)
        assert len(scope_checks) == 2 and scope_checks[0] == scope_checks[1]
        assert module.verify_exit(store, directory, run_id, role)['worker_exited'] is True
    assert signals == [(_subject(evidence['subjects'][role]).pid, module.signal.SIGKILL)]
    assert set(closed) == {value.pid for value in subjects}


def test_injection_refuses_wrong_parent_before_signalling_and_closes_descriptor(tmp_path, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    from src.ambit import controller_network_collector_exit as module
    from src.ambit.controller_capture import _subject
    store, directory, run_id, evidence = retained_exit(tmp_path, monkeypatch)
    (directory / 'collector-exit.json').unlink()
    observed = _subject(evidence['subjects'][ROLES[0]])
    wrong_parent = replace(observed, proc_stat=observed.proc_stat.replace(b'999', b'998'))
    signals, closed = [], []
    handle = SimpleNamespace(subject=wrong_parent, send=lambda number: signals.append(number),
                             close=lambda: closed.append(True))
    monkeypatch.setattr(module.PinnedProcess, 'open', lambda pid: handle)
    monkeypatch.setattr(module, '_scope_population', lambda *args: True)
    with pytest.raises(ValueError, match='parent'):
        module.inject_exit({}, store, directory, SimpleNamespace(pid=999), run_id, 'dns')
    assert not signals and closed == [True]
    assert not (directory / 'collector-exit.json').exists()
