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
        def settimeout(self, value): pass
        def connect(self, value): pass
        def sendall(self, value): raise AssertionError("untrusted receiver received claims")
    monkeypatch.setattr(module.socket, "socket", lambda *args: Connection())
    monkeypatch.setattr(module, "peer_identity", lambda connection: (99, 123, 123))
    client = module.ControllerCaptureClient(run_id="run-a", socket_path=Path("/fixture/socket"))
    with pytest.raises(ValueError, match="root-authenticated"):
        client.propose(stage=WorkflowStageV02.PREPARE, kind="begin-tool", payload=b"claim")
