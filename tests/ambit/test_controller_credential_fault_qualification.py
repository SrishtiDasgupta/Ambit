from __future__ import annotations

import pytest

from src.ambit import controller_credential_fault_qualification as fault
from src.ambit.controller_capture import _canonical
from tests.ambit.test_controller_credential_lifecycle import fixture, record


def failed_boundary(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(fault, 'clock', captured._clock)
    record(captured, frozen, args)
    root = output / 'credential-capture'
    proof = fault.make_policy_unsafe(captured, root, args['launch_plan_sha256'])
    with pytest.raises(ValueError, match='unsafe controller capture source'):
        record(captured, frozen, args, sequence=2)
    return captured, frozen, output, args, proof


def test_real_policy_input_rejection_retains_the_completed_prefix(tmp_path, monkeypatch):
    captured, frozen, output, args, proof = failed_boundary(tmp_path, monkeypatch)
    before = {str(p): p.read_bytes() for p in output.rglob('*') if p.is_file()}
    result = fault.verify_failed_boundary(captured, output, frozen.run_id, proof)
    assert result == {'completed_snapshot_count': 1, 'failed_sequence': 2}
    assert {str(p): p.read_bytes() for p in output.rglob('*') if p.is_file()} == before
    assert not (output / 'credential-capture/proposal-000002/snapshot').exists()
    with pytest.raises(ValueError, match='failed'):
        record(captured, frozen, args, sequence=2)
    assert len(captured._load(frozen.run_id)[1]) == 2


@pytest.mark.parametrize('change', ['policy-bytes', 'policy-mode', 'failure-sequence',
                                  'receipt', 'success-marker', 'first-snapshot', 'identity'])
def test_failed_boundary_replay_rejects_substitution_and_false_success(tmp_path, monkeypatch, change):
    captured, frozen, output, args, proof = failed_boundary(tmp_path, monkeypatch)
    root = output / 'credential-capture'
    if change == 'policy-bytes':
        (root / 'classification.json').write_bytes(b'{}\n')
    elif change == 'policy-mode':
        (root / 'classification.json').chmod(0o400)
    elif change == 'failure-sequence':
        path = root / 'failure.json'
        path.chmod(0o600)
        path.write_bytes(_canonical({'failure_code': 'credential-boundary-incomplete', 'sequence': 1}))
        path.chmod(0o400)
    elif change == 'receipt':
        captured._write(root / 'proposal-000002/receipt.json', b'{}\n')
    elif change == 'success-marker':
        captured._write(output / 'SHA256SUMS', b'false-success\n')
    elif change == 'first-snapshot':
        proof['first_snapshot_manifest_sha256'] = '0' * 64
    else:
        proof['policy_after']['inode'] += 1
    with pytest.raises(ValueError):
        fault.verify_failed_boundary(captured, output, frozen.run_id, proof)


def test_injection_refuses_a_sealed_lifecycle_without_mutating_policy(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    root = output / 'credential-capture'
    captured._write(root / 'SHA256SUMS', b'sealed\n')
    before = (root / 'classification.json').stat()
    with pytest.raises(ValueError, match='unsealed'):
        fault.make_policy_unsafe(captured, root, args['launch_plan_sha256'])
    after = (root / 'classification.json').stat()
    assert (before.st_mode, before.st_ctime_ns) == (after.st_mode, after.st_ctime_ns)


def test_contract_and_request_coverage_include_failed_unacknowledged_request():
    from src.ambit.controller_capture_fault_qualification import fault_contract, _verify_requests, CASES
    assert fault.CASE in CASES
    assert fault_contract(fault.CASE)['injection'] == 'make-unsealed-credential-policy-owner-writable'
    records = [{'request': {'stage': 'prepare', 'kind': kind,
                           'payload_sha256': fault.base._sha(_canonical(payload))}}
               for kind, payload in [('begin-tool', {'action': 'await-injection'}),
                                     ('end-tool', {'released': True})]]
    _verify_requests(fault.CASE, records)
    with pytest.raises(ValueError, match='coverage'):
        _verify_requests(fault.CASE, records[:1])


def test_negative_response_validation_never_accepts_success_or_timeout():
    request = fault.second_request('fixture')
    good = {'request': request, 'responses': [fault.REJECTION, fault.REJECTION]}
    fault.verify_worker_responses(_canonical(good), 'fixture')
    for response in ({'verification': 'pass'}, {'reason': 'timeout'}, {}):
        with pytest.raises(ValueError, match='rejection'):
            fault.verify_worker_responses(_canonical({**good, 'responses': [fault.REJECTION, response]}), 'fixture')
    with pytest.raises(ValueError):
        fault.verify_worker_responses(_canonical(good), 'other-run')


def test_worker_retains_both_wire_responses_before_waiting_for_containment(monkeypatch):
    events, sent, output = [], [], []
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, value): assert value == 1
        def connect(self, value): assert value == '/fixture.sock'
        def sendall(self, value): sent.append(value)
    class Client:
        def __init__(self, **kwargs): pass
        def propose(self, **kwargs): events.append('acknowledged-first')
    class Contained(Exception): pass
    monkeypatch.setattr(fault, 'ControllerCaptureClient', Client)
    monkeypatch.setattr(fault.socket, 'socket', lambda *args: Connection())
    monkeypatch.setattr(fault, 'peer_identity', lambda connection: (999, 0, 0))
    monkeypatch.setattr(fault, 'receive_line', lambda connection: _canonical(fault.REJECTION))
    monkeypatch.setattr(fault.signal, 'signal', lambda *args: None)
    monkeypatch.setattr(fault.signal, 'pause', lambda: (_ for _ in ()).throw(Contained()))
    monkeypatch.setattr(fault.os, 'write', lambda fd, payload: output.append(payload))
    with pytest.raises(Contained):
        fault.worker({'run_id': 'fixture', 'socket': '/fixture.sock'}, lambda: events.append('released'))
    assert events == ['acknowledged-first', 'released']
    assert sent == [_canonical(fault.second_request('fixture'))] * 2
    assert len(output) == 1
    fault.verify_worker_responses(output[0], 'fixture')


@pytest.mark.parametrize('key,value', [('worker_exited', False), ('receiver_alive', False),
                                     ('cgroup_populated_after', True), ('launch_disposition', 'completed'),
                                     ('collector_exits', {'dns': True})])
def test_full_replay_rejects_incomplete_containment_before_accepting_failure(tmp_path, monkeypatch, key, value):
    captured, frozen, output, args, change = failed_boundary(tmp_path, monkeypatch)
    directory = output.parent
    proof = {'schema_version': 'ambit.controller-credential-policy-fault/v0.1', 'run_id': frozen.run_id,
             'receiver_pid': 999, 'worker': {}, 'collectors': {role: {} for role in fault.ROLES},
             'collector_exits': {role: True for role in fault.ROLES}, 'worker_exited': True,
             'receiver_alive': True, 'cgroup_populated_after': False, 'launch_disposition': 'launch-failed',
             'completed_boottime_ns': 100}
    captured._write(directory / 'credential-injection.json', _canonical(change))
    captured._write(directory / 'credential-containment.json', _canonical({**proof, key: value}))
    with pytest.raises(ValueError, match='containment'):
        fault.verify(captured, directory, frozen.run_id)
