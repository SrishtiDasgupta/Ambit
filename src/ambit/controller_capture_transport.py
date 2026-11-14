"""Authenticated local transport for controller stage proposals, not observations."""

from __future__ import annotations

import hashlib
import json
import socket
import struct
from pathlib import Path
from typing import Callable, Protocol

from .controller_capture import ControllerCaptureStore, ControllerProcessObservation, _canonical
from .controller_capture_linux import observe_controller_process
from .observation_delivery import ObservationDelivery
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_launch_request import launch_document
from .schemas.workflow_inspection_request import inspection_document
from .schemas.workflow_observation_request import observation_document
from .schemas.workflow_command_request import command_document
from .schemas.workflow_tool_protocol import WorkflowToolCall, WorkflowToolExchange, WorkflowToolName
from .storage.jsonl_workflow_tool_journal import encode_workflow_tool_journal


_REQUEST = "ambit.controller-capture-request/v0.1"
_PROPOSAL = "ambit.controller-capture-proposal/v0.1"
_RESPONSE = "ambit.controller-capture-response/v0.1"
_MAX = 64 * 1024


class WorkflowCaptureSink(Protocol):
    def before_tool(self, call: WorkflowToolCall) -> None: ...
    def after_tool(self, exchange: WorkflowToolExchange, *, next_stage: WorkflowStageV02) -> None: ...


def peer_identity(connection: socket.socket) -> tuple[int, int, int]:
    """Read process identity from the Linux kernel, never from request JSON."""
    if not hasattr(socket, "SO_PEERCRED"):
        raise ValueError("controller capture requires Linux SO_PEERCRED")
    return struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))


def receive_line(connection: socket.socket) -> bytes:
    payload = bytearray()
    while len(payload) <= _MAX:
        block = connection.recv(min(4096, _MAX + 1 - len(payload)))
        if not block:
            break
        payload.extend(block)
        if b"\n" in block:
            break
    if not payload.endswith(b"\n") or payload.count(b"\n") != 1 or len(payload) > _MAX:
        raise ValueError("controller capture message is incomplete or oversized")
    return bytes(payload)


def handle_controller_capture_request(
    *, store: ControllerCaptureStore, peer_pid: int, peer_uid: int, payload: bytes,
    observer: Callable[[int], ControllerProcessObservation] | None = None,
    after_record: Callable[[str, dict[str, object], dict[str, object]], None] | None = None,
) -> bytes:
    if len(payload) > _MAX:
        raise ValueError("controller capture request is oversized")
    value = json.loads(payload)
    if (isinstance(value, dict) and set(value) == {"schema_version", "action"}
            and value.get("schema_version") == _REQUEST and value.get("action") == "probe"
            and peer_uid == store.trusted_uid and _canonical(value) == payload):
        return _canonical({"schema_version": _RESPONSE, "collector_runtime_sha256": store.runtime_sha256,
                           "disposition": "capture-receiver-ready", "verification": "pass"})
    if (not isinstance(value, dict) or set(value) != {"schema_version", "run_id", "action", "event"}
            or value.get("schema_version") not in {_REQUEST, _PROPOSAL} or value.get("action") != "record"
            or _canonical(value) != payload):
        raise ValueError("controller capture request is invalid")
    subject = observe_controller_process(pid=peer_pid) if observer is None else observer(peer_pid)
    receipt = store.record(run_id=value["run_id"], request=value["event"], peer_pid=peer_pid,
                           peer_uid=peer_uid, subject=subject)
    if after_record is not None:
        after_record(value["run_id"], value["event"], receipt)
    if value['schema_version'] == _PROPOSAL:
        # Live workflows send optional metadata without waiting for a receipt.
        # Authentication and recording use exactly the same native peer checks.
        return b''
    return _canonical({"schema_version": _RESPONSE, "run_id": value["run_id"],
                       "receipt": receipt, "verification": "pass"})


class ControllerCaptureClient:
    """Send optional metadata to an authenticated receiver without waiting on it.

    A local send is not proof of durable receipt or native action attribution.
    Failed/partial sends are not retried; sequence gaps remain detectable.
    """

    def __init__(self, *, run_id: str, socket_path: Path) -> None:
        if not socket_path.is_absolute() or ".." in socket_path.parts:
            raise ValueError("controller capture client configuration is invalid")
        self.run_id, self.socket_path = run_id, socket_path
        self._sequence = 0
        self._delivery = ObservationDelivery()

    @property
    def delivery_status(self) -> dict:
        return {**self._delivery.status,
                'locally_submitted': self._delivery.attempts - self._delivery.failures,
                'dropped_or_uncertain': self._delivery.failures,
                'receiver_acknowledgement': 'not-requested'}

    def _send(self, stage: WorkflowStageV02, kind: str, payload: bytes) -> None:
        self._sequence += 1
        event = {"sequence": self._sequence, "stage": stage.value,
                 "kind": kind, "payload_sha256": hashlib.sha256(payload).hexdigest()}
        request = _canonical({"schema_version": _PROPOSAL, "action": "record", "run_id": self.run_id, "event": event})
        def send_once():
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.setblocking(False)
                connection.connect(str(self.socket_path))
                _pid, uid, _gid = peer_identity(connection)
                if uid != 0:
                    raise ValueError("controller capture service is not root-authenticated")
                if connection.send(request) != len(request):
                    raise OSError('partial controller proposal send; outcome unknown')
        self._delivery.attempt(send_once)

    def propose(self, *, stage: WorkflowStageV02, kind: str, payload: bytes) -> None:
        """Submit any controller's proposal; payload bytes are represented by hash."""
        if not isinstance(stage, WorkflowStageV02) or not isinstance(payload, bytes):
            raise ValueError("controller proposal is invalid")
        self._send(stage, kind, payload)

    def before_tool(self, call: WorkflowToolCall) -> None:
        if call.run_id != self.run_id:
            raise ValueError("controller capture call run disagrees")
        document = {"run_id": call.run_id, "sequence": call.sequence, "stage": call.stage.value,
                    "tool": call.tool.value, "artifact_ids": list(call.artifact_ids),
                    "attempt_id": call.attempt_id, "operation_id": call.operation_id,
                    "launch": launch_document(call.launch),
                    "inspection": inspection_document(call.inspection),
                    "observation": observation_document(call.observation),
                    "command": command_document(call.command)}
        self._send(call.stage, "begin-tool", _canonical(document))

    def after_tool(self, exchange: WorkflowToolExchange, *, next_stage: WorkflowStageV02) -> None:
        if exchange.call.run_id != self.run_id:
            raise ValueError("controller capture exchange run disagrees")
        payload = encode_workflow_tool_journal((exchange,))
        self._send(exchange.call.stage, "end-tool", payload)
        if (exchange.call.tool is WorkflowToolName.COMPLETE_RUN
                and next_stage in {WorkflowStageV02.TERMINAL_SUCCESS, WorkflowStageV02.TERMINAL_FAILURE}):
            self._send(next_stage, "terminal", payload)
