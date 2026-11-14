from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.controller_capture_transport import handle_controller_capture_request
from src.ambit.schemas.state_change_records import WorkflowStageV02
from tests.ambit.test_controller_capture import store, subject


def test_transport_uses_kernel_peer_identity_and_has_no_enrollment_or_observe_action(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    request = {"schema_version": "ambit.controller-capture-request/v0.1", "run_id": frozen.run_id,
               "action": "record", "event": {"sequence": 1, "stage": "prepare",
               "kind": "begin-tool", "payload_sha256": "b" * 64}}
    encode = lambda value: (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    output = handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=39200065,
                                               payload=encode(request), observer=lambda pid: subject(pid=pid))
    assert json.loads(output)["receipt"]["evidence_kind"] == "proposed"
    for action in ("enroll", "observe"):
        with pytest.raises(ValueError, match="request"):
            handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=39200065,
                                               payload=encode({**request, "action": action}), observer=lambda pid: subject(pid=pid))
    with pytest.raises(ValueError, match="request"):
        handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=39200065,
                                           payload=encode({**request, "peer_pid": 999}), observer=lambda pid: subject(pid=pid))


def test_transport_never_trusts_same_uid_as_controller_membership(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    request = {"schema_version": "ambit.controller-capture-request/v0.1", "run_id": frozen.run_id,
               "action": "record", "event": {"sequence": 1, "stage": "prepare",
               "kind": "begin-tool", "payload_sha256": "b" * 64}}
    payload = (json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(ValueError, match="process lifetime"):
        handle_controller_capture_request(store=captured, peer_pid=999, peer_uid=39200065,
                                           payload=payload, observer=lambda pid: subject(pid=pid))


def test_client_rejects_nonroot_receiver_before_sending_claims(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.ambit.controller_capture_transport as module
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def setblocking(self, value): assert value is False
        def connect(self, value): pass
        def send(self, value): raise AssertionError("untrusted receiver received claims")
    monkeypatch.setattr(module.socket, "socket", lambda *args: Connection())
    monkeypatch.setattr(module, "peer_identity", lambda connection: (99, 123, 123))
    client = module.ControllerCaptureClient(run_id="run-a", socket_path=Path("/fixture/socket"))
    client.propose(stage=WorkflowStageV02.PREPARE, kind="begin-tool", payload=b"claim")
    assert client.delivery_status['last_failure_type'] == 'ValueError'
    assert client.delivery_status['dropped_or_uncertain'] == 1
    assert client.delivery_status['locally_submitted'] == 0


def test_nonblocking_proposal_uses_same_authenticated_recording_without_ack(tmp_path):
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    request = {'schema_version': 'ambit.controller-capture-proposal/v0.1', 'run_id': frozen.run_id,
               'action': 'record', 'event': {'sequence': 1, 'stage': 'prepare',
               'kind': 'begin-tool', 'payload_sha256': 'b' * 64}}
    payload = (json.dumps(request, sort_keys=True, separators=(',', ':')) + '\n').encode()
    response = handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=39200065,
        payload=payload, observer=lambda pid: subject(pid=pid))
    assert response == b''
    assert len(captured._load(frozen.run_id)[1]) == 1
    # The new optional transport must not turn a same-UID foreign process into
    # a member of the observed workflow.
    with pytest.raises(ValueError, match='process lifetime'):
        handle_controller_capture_request(store=captured, peer_pid=999, peer_uid=39200065,
            payload=payload, observer=lambda pid: subject(pid=pid))


def test_lost_proposal_cannot_be_hidden_by_reusing_or_skipping_sequence(tmp_path):
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    request = {'schema_version': 'ambit.controller-capture-proposal/v0.1', 'run_id': frozen.run_id,
               'action': 'record', 'event': {'sequence': 2, 'stage': 'prepare',
               'kind': 'end-tool', 'payload_sha256': 'b' * 64}}
    payload = (json.dumps(request, sort_keys=True, separators=(',', ':')) + '\n').encode()
    with pytest.raises(ValueError, match='sequence disagrees'):
        handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=39200065,
            payload=payload, observer=lambda pid: subject(pid=pid))
    assert len(captured._load(frozen.run_id)[1]) == 0
