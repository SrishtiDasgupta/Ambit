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
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_launch_request import launch_document
from .schemas.workflow_inspection_request import inspection_document
from .schemas.workflow_observation_request import observation_document
from .schemas.workflow_command_request import command_document
from .schemas.workflow_tool_protocol import WorkflowToolCall, WorkflowToolExchange, WorkflowToolName
from .storage.jsonl_workflow_tool_journal import encode_workflow_tool_journal


_REQUEST = "ambit.controller-capture-request/v0.1"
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
            or value.get("schema_version") != _REQUEST or value.get("action") != "record"
            or _canonical(value) != payload):
        raise ValueError("controller capture request is invalid")
    subject = observe_controller_process(pid=peer_pid) if observer is None else observer(peer_pid)
    receipt = store.record(run_id=value["run_id"], request=value["event"], peer_pid=peer_pid,
                           peer_uid=peer_uid, subject=subject)
    if after_record is not None:
        after_record(value["run_id"], value["event"], receipt)
    return _canonical({"schema_version": _RESPONSE, "run_id": value["run_id"],
                       "receipt": receipt, "verification": "pass"})


class ControllerCaptureClient:
    """Controller-side producer of proposals with root-authenticated receipts."""

    def __init__(self, *, run_id: str, socket_path: Path, timeout_seconds: float = 10) -> None:
        if not socket_path.is_absolute() or ".." in socket_path.parts or timeout_seconds <= 0:
            raise ValueError("controller capture client configuration is invalid")
        self.run_id, self.socket_path, self.timeout_seconds = run_id, socket_path, timeout_seconds
        self._sequence = 0

    def _send(self, stage: WorkflowStageV02, kind: str, payload: bytes) -> None:
        event = {"sequence": self._sequence + 1, "stage": stage.value,
                 "kind": kind, "payload_sha256": hashlib.sha256(payload).hexdigest()}
        request = _canonical({"schema_version": _REQUEST, "action": "record", "run_id": self.run_id, "event": event})
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(self.timeout_seconds)
            connection.connect(str(self.socket_path))
            _pid, uid, _gid = peer_identity(connection)
            if uid != 0:
                raise ValueError("controller capture service is not root-authenticated")
            connection.sendall(request)
            response = json.loads(receive_line(connection))
        if (set(response) != {"schema_version", "run_id", "receipt", "verification"}
                or response.get("schema_version") != _RESPONSE or response.get("run_id") != self.run_id
                or response.get("verification") != "pass"
                or response["receipt"].get("sequence") != event["sequence"]
                or type(response["receipt"].get("sequence")) is not int
                or response["receipt"].get("request_sha256") != hashlib.sha256(_canonical(event)).hexdigest()
                or response["receipt"].get("evidence_kind") != "proposed"):
            raise ValueError("controller capture receipt is invalid")
        self._sequence += 1

    def propose(self, *, stage: WorkflowStageV02, kind: str, payload: bytes) -> None:
        """Record any controller's proposal; payload bytes are committed by hash."""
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
