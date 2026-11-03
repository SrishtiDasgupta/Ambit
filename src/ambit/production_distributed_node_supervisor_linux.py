"""Root-owned cross-process lifecycle for one distributed capture node."""

from __future__ import annotations

import json
import os
import socket
import stat
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from .production_distributed_node_helper_linux import (
    ProductionDistributedNodeLiveCapture,
    finalize_production_distributed_node_capture,
    retain_production_distributed_node_failure_evidence,
)
from .schemas.production_distributed_capture import (
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from .storage.json_production_distributed_capture import (
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_record,
)


PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01 = (
    "ambit.production-distributed-node-supervisor/v0.1"
)
_MAX_REQUEST_BYTES = 4 * 1024
_MAX_RESPONSE_BYTES = 1024 * 1024


class ProductionDistributedNodeSupervisorLinuxError(RuntimeError):
    """Raised after the supervisor aborts every live collector it owns."""


class ProductionDistributedNodeSupervisorUnavailableError(
    ProductionDistributedNodeSupervisorLinuxError
):
    """Raised only for a transiently absent or unreachable supervisor socket."""


PeerUidObserver = Callable[[socket.socket], int]


class SupervisorListener(Protocol):
    def accept(self) -> tuple[socket.socket, object]: ...
    def close(self) -> None: ...


ListenerFactory = Callable[
    [Path, int], tuple[SupervisorListener, tuple[int, int]]
]
SocketCleaner = Callable[[Path, tuple[int, int]], None]


@dataclass(frozen=True)
class ProductionDistributedNodeActivationRequest:
    """Exact scheduler task that triggers deferred collector activation."""

    job_id: int
    step_number: int
    local_task_id: int
    task_pid: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
            or isinstance(self.local_task_id, bool)
            or not isinstance(self.local_task_id, int)
            or self.local_task_id < 0
            or isinstance(self.task_pid, bool)
            or not isinstance(self.task_pid, int)
            or self.task_pid < 1
        ):
            raise ProductionDistributedNodeSupervisorLinuxError(
                "supervisor activation request is invalid"
            )


@dataclass(frozen=True)
class ProductionDistributedNodeSupervisorStatus:
    """Root-authenticated waiting or live state returned to a prolog client."""

    run_id: str
    job_id: int
    node_name: str
    state: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.run_id, str)
            or not self.run_id
            or not self.run_id.isascii()
            or any(character.isspace() for character in self.run_id)
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or not isinstance(self.node_name, str)
            or not self.node_name
            or not self.node_name.isascii()
            or any(character.isspace() for character in self.node_name)
            or self.state not in {"waiting", "live"}
        ):
            raise ProductionDistributedNodeSupervisorLinuxError(
                "supervisor status is invalid"
            )


DeferredActivator = Callable[
    [ProductionDistributedNodeActivationRequest],
    ProductionDistributedNodeLiveCapture,
]


def _canonical_request(action: str) -> bytes:
    return (
        json.dumps(
            {
                "action": action,
                "schema_version": (
                    PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")


def _activation_request(
    value: ProductionDistributedNodeActivationRequest,
) -> bytes:
    return (
        json.dumps(
            {
                "action": "activate",
                "job_id": value.job_id,
                "local_task_id": value.local_task_id,
                "schema_version": (
                    PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01
                ),
                "step_number": value.step_number,
                "task_pid": value.task_pid,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")


def _registration_request(
    value: ProductionDistributedNodeActivationRequest,
) -> bytes:
    document = json.loads(_activation_request(value))
    document["action"] = "register-rank"
    return (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _decode_activation_request(
    payload: bytes,
) -> ProductionDistributedNodeActivationRequest:
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document)
            != {
                "action",
                "job_id",
                "local_task_id",
                "schema_version",
                "step_number",
                "task_pid",
            }
            or document["action"] != "activate"
            or document["schema_version"]
            != PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01
            or _activation_request(
                ProductionDistributedNodeActivationRequest(
                    job_id=document["job_id"],
                    step_number=document["step_number"],
                    local_task_id=document["local_task_id"],
                    task_pid=document["task_pid"],
                )
            )
            != payload
        ):
            raise ValueError("noncanonical")
        return ProductionDistributedNodeActivationRequest(
            job_id=document["job_id"],
            step_number=document["step_number"],
            local_task_id=document["local_task_id"],
            task_pid=document["task_pid"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor activation request is invalid"
        ) from exc


def _decode_registration_request(
    payload: bytes,
) -> ProductionDistributedNodeActivationRequest:
    try:
        document = json.loads(payload)
        document["action"] = "activate"
        canonical = (
            json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode("ascii")
        value = _decode_activation_request(canonical)
        if _registration_request(value) != payload:
            raise ValueError("noncanonical")
        return value
    except (KeyError, TypeError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor rank registration request is invalid"
        ) from exc


def _encode_status(value: ProductionDistributedNodeSupervisorStatus) -> bytes:
    return (
        json.dumps(
            {
                "job_id": value.job_id,
                "node_name": value.node_name,
                "run_id": value.run_id,
                "schema_version": (
                    PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01
                ),
                "state": value.state,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("ascii")


def _decode_status(payload: bytes) -> ProductionDistributedNodeSupervisorStatus:
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document)
            != {"job_id", "node_name", "run_id", "schema_version", "state"}
            or document["schema_version"]
            != PRODUCTION_DISTRIBUTED_NODE_SUPERVISOR_SCHEMA_V01
        ):
            raise ValueError("fields")
        result = ProductionDistributedNodeSupervisorStatus(
            run_id=document["run_id"],
            job_id=document["job_id"],
            node_name=document["node_name"],
            state=document["state"],
        )
        if _encode_status(result) != payload:
            raise ValueError("noncanonical")
        return result
    except (KeyError, TypeError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor status is invalid"
        ) from exc


def _safe_parent(path: Path, trusted_uid: int) -> None:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or len(os.fsencode(path)) > 100
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket path is invalid"
        )
    try:
        metadata = path.parent.lstat()
    except OSError as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket parent is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != trusted_uid
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket parent is unsafe"
        )


def _linux_peer_uid(connection: socket.socket) -> int:
    try:
        option = getattr(socket, "SO_PEERCRED")
        payload = connection.getsockopt(
            socket.SOL_SOCKET, option, struct.calcsize("3i")
        )
        _, uid, _ = struct.unpack("3i", payload)
    except (AttributeError, OSError, struct.error) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor peer credentials are unavailable"
        ) from exc
    return uid


def _open_linux_listener(
    path: Path, trusted_uid: int
) -> tuple[socket.socket, tuple[int, int]]:
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(path))
        os.chmod(path, 0o600)
        metadata = path.lstat()
        if (
            not stat.S_ISSOCK(metadata.st_mode)
            or metadata.st_uid != trusted_uid
            or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe socket")
        listener.listen(socket.SOMAXCONN)
    except Exception:
        listener.close()
        raise
    return listener, (metadata.st_dev, metadata.st_ino)


def _clean_linux_socket(path: Path, identity: tuple[int, int]) -> None:
    try:
        current = path.lstat()
        if (current.st_dev, current.st_ino) == identity:
            path.unlink()
    except FileNotFoundError:
        pass


def _receive(connection: socket.socket, maximum: int) -> bytes:
    payload = bytearray()
    while True:
        block = connection.recv(min(4096, maximum + 1 - len(payload)))
        if not block:
            break
        payload.extend(block)
        if len(payload) > maximum:
            raise ProductionDistributedNodeSupervisorLinuxError(
                "supervisor message is oversized"
            )
    if not payload:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor message is absent"
        )
    return bytes(payload)


def run_production_distributed_node_supervisor(
    *,
    live: ProductionDistributedNodeLiveCapture,
    socket_path: Path,
    terminal_path: Path,
    failure_evidence_path: Path,
    request_timeout_seconds: float = 30.0,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
    peer_uid_observer: PeerUidObserver = _linux_peer_uid,
    listener_factory: ListenerFactory = _open_linux_listener,
    socket_cleaner: SocketCleaner = _clean_linux_socket,
) -> ProductionNodeCaptureTerminal:
    """Own one live runtime across prolog and epilog process boundaries."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if (
        not isinstance(live, ProductionDistributedNodeLiveCapture)
        or uid != 0
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
        or not isinstance(request_timeout_seconds, (int, float))
        or isinstance(request_timeout_seconds, bool)
        or not 0 < request_timeout_seconds <= 300
        or not callable(peer_uid_observer)
        or not callable(listener_factory)
        or not callable(socket_cleaner)
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor inputs are invalid"
        )
    _safe_parent(socket_path, trusted_uid)
    if socket_path.exists() or socket_path.is_symlink():
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket already exists"
        )
    listener: SupervisorListener | None = None
    socket_identity: tuple[int, int] | None = None
    terminal: ProductionNodeCaptureTerminal | None = None
    try:
        listener, socket_identity = listener_factory(socket_path, trusted_uid)
        while terminal is None:
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(float(request_timeout_seconds))
                if peer_uid_observer(connection) != trusted_uid:
                    raise ProductionDistributedNodeSupervisorLinuxError(
                        "supervisor peer is not trusted"
                    )
                request = _receive(connection, _MAX_REQUEST_BYTES)
                if request == _canonical_request("status"):
                    response = encode_production_distributed_capture_record(
                        live.ready
                    )
                elif request == _canonical_request("finalize"):
                    terminal = finalize_production_distributed_node_capture(
                        live=live,
                        terminal_path=terminal_path,
                        failure_evidence_path=failure_evidence_path,
                    )
                    response = encode_production_distributed_capture_record(
                        terminal
                    )
                else:
                    raise ProductionDistributedNodeSupervisorLinuxError(
                        "supervisor request is invalid"
                    )
                connection.sendall(response)
        return terminal
    except Exception as exc:
        if terminal is None:
            try:
                live.runtime.abort("distributed-node-supervisor-failed")
            except Exception:
                pass
        if isinstance(exc, ProductionDistributedNodeSupervisorLinuxError):
            raise
        raise ProductionDistributedNodeSupervisorLinuxError(
            "distributed node supervisor failed"
        ) from exc
    finally:
        if listener is not None:
            listener.close()
        if socket_identity is not None:
            try:
                socket_cleaner(socket_path, socket_identity)
            except OSError:
                pass


def run_production_distributed_deferred_node_supervisor(
    *,
    run_id: str,
    job_id: int,
    node_name: str,
    activator: DeferredActivator,
    socket_path: Path,
    terminal_path: Path,
    failure_evidence_path: Path,
    request_timeout_seconds: float = 30.0,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
    peer_uid_observer: PeerUidObserver = _linux_peer_uid,
    listener_factory: ListenerFactory = _open_linux_listener,
    socket_cleaner: SocketCleaner = _clean_linux_socket,
) -> ProductionNodeCaptureTerminal:
    """Wait in prolog state, activate at post-fork, and finalize at epilog."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    status = ProductionDistributedNodeSupervisorStatus(
        run_id=run_id,
        job_id=job_id,
        node_name=node_name,
        state="waiting",
    )
    if (
        uid != 0
        or not callable(activator)
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
        or not isinstance(request_timeout_seconds, (int, float))
        or isinstance(request_timeout_seconds, bool)
        or not 0 < request_timeout_seconds <= 300
        or not callable(peer_uid_observer)
        or not callable(listener_factory)
        or not callable(socket_cleaner)
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "deferred supervisor inputs are invalid"
        )
    _safe_parent(socket_path, trusted_uid)
    if socket_path.exists() or socket_path.is_symlink():
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket already exists"
        )
    listener: SupervisorListener | None = None
    socket_identity: tuple[int, int] | None = None
    live: ProductionDistributedNodeLiveCapture | None = None
    terminal: ProductionNodeCaptureTerminal | None = None
    try:
        listener, socket_identity = listener_factory(socket_path, trusted_uid)
        while terminal is None:
            connection, _ = listener.accept()
            with connection:
                connection.settimeout(float(request_timeout_seconds))
                if peer_uid_observer(connection) != trusted_uid:
                    raise ProductionDistributedNodeSupervisorLinuxError(
                        "supervisor peer is not trusted"
                    )
                request = _receive(connection, _MAX_REQUEST_BYTES)
                if request == _canonical_request("probe"):
                    response = _encode_status(status)
                elif request.startswith(b'{"action":"activate",'):
                    if live is not None:
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "supervisor activation was already consumed"
                        )
                    activation = _decode_activation_request(request)
                    if (
                        activation.job_id != job_id
                        or activation.local_task_id != 0
                    ):
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "activation is outside the frozen one-task node profile"
                        )
                    try:
                        live = activator(activation)
                    except Exception as exc:
                        retain_production_distributed_node_failure_evidence(
                            destination=failure_evidence_path,
                            stage="supervisor-activation",
                            reason_code="supervisor-activation-failed",
                            exc=exc,
                        )
                        raise
                    if (
                        not isinstance(live, ProductionDistributedNodeLiveCapture)
                        or live.ready.run_id != run_id
                        or live.ready.job_id != job_id
                        or live.ready.node_name != node_name
                        or live.identity.node_name != node_name
                    ):
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "activated runtime disagrees with supervisor identity"
                        )
                    status = ProductionDistributedNodeSupervisorStatus(
                        run_id=run_id,
                        job_id=job_id,
                        node_name=node_name,
                        state="live",
                    )
                    response = encode_production_distributed_capture_record(
                        live.ready
                    )
                elif request.startswith(b'{"action":"register-rank",'):
                    if live is None:
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "cannot register a rank before node capture is active"
                        )
                    registration = _decode_registration_request(request)
                    if (
                        registration.job_id != job_id
                        or registration.local_task_id < 1
                        or not callable(getattr(live.runtime, "register_rank", None))
                    ):
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "rank registration is outside the live node capture"
                        )
                    live.runtime.register_rank(registration)
                    response = _canonical_request("rank-registered")
                elif request == _canonical_request("status"):
                    if live is None:
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "node capture is not active"
                        )
                    response = encode_production_distributed_capture_record(
                        live.ready
                    )
                elif request == _canonical_request("finalize"):
                    if live is None:
                        raise ProductionDistributedNodeSupervisorLinuxError(
                            "cannot finalize an inactive node capture"
                        )
                    terminal = finalize_production_distributed_node_capture(
                        live=live,
                        terminal_path=terminal_path,
                        failure_evidence_path=failure_evidence_path,
                    )
                    response = encode_production_distributed_capture_record(
                        terminal
                    )
                else:
                    raise ProductionDistributedNodeSupervisorLinuxError(
                        "supervisor request is invalid"
                    )
                connection.sendall(response)
        return terminal
    except Exception as exc:
        if live is not None and terminal is None:
            try:
                live.runtime.abort("distributed-node-supervisor-failed")
            except Exception:
                pass
        if isinstance(exc, ProductionDistributedNodeSupervisorLinuxError):
            raise
        raise ProductionDistributedNodeSupervisorLinuxError(
            "deferred distributed node supervisor failed"
        ) from exc
    finally:
        if listener is not None:
            listener.close()
        if socket_identity is not None:
            try:
                socket_cleaner(socket_path, socket_identity)
            except OSError:
                pass


def request_production_distributed_node_supervisor(
    *,
    socket_path: Path,
    action: str,
    expected_run_id: str,
    expected_job_id: int,
    expected_node_name: str,
    timeout_seconds: float = 30.0,
    trusted_uid: int = 0,
) -> ProductionNodeCaptureReady | ProductionNodeCaptureTerminal:
    """Request status or finalization through one exact trusted socket."""

    if action not in {"status", "finalize"}:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor action is invalid"
        )
    payload = _exchange_supervisor_request(
        socket_path=socket_path,
        request=_canonical_request(action),
        timeout_seconds=timeout_seconds,
        trusted_uid=trusted_uid,
    )
    try:
        result = decode_production_distributed_capture_record(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor response is invalid"
        ) from exc
    expected_type = (
        ProductionNodeCaptureReady
        if action == "status"
        else ProductionNodeCaptureTerminal
    )
    if (
        not isinstance(result, expected_type)
        or result.run_id != expected_run_id
        or result.job_id != expected_job_id
        or result.node_name != expected_node_name
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor response disagrees with the requested lifecycle"
        )
    return result


def probe_production_distributed_node_supervisor(
    *,
    socket_path: Path,
    expected_run_id: str,
    expected_job_id: int,
    expected_node_name: str,
    timeout_seconds: float = 30.0,
    trusted_uid: int = 0,
) -> ProductionDistributedNodeSupervisorStatus:
    """Return the authenticated waiting/live state without activating capture."""

    payload = _exchange_supervisor_request(
        socket_path=socket_path,
        request=_canonical_request("probe"),
        timeout_seconds=timeout_seconds,
        trusted_uid=trusted_uid,
    )
    status = _decode_status(payload)
    if (
        status.run_id != expected_run_id
        or status.job_id != expected_job_id
        or status.node_name != expected_node_name
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor status disagrees with the requested lifecycle"
        )
    return status


def activate_production_distributed_node_supervisor(
    *,
    socket_path: Path,
    activation: ProductionDistributedNodeActivationRequest,
    expected_run_id: str,
    expected_node_name: str,
    timeout_seconds: float = 30.0,
    trusted_uid: int = 0,
) -> ProductionNodeCaptureReady:
    """Activate capture for one exact post-fork scheduler task."""

    payload = _exchange_supervisor_request(
        socket_path=socket_path,
        request=_activation_request(activation),
        timeout_seconds=timeout_seconds,
        trusted_uid=trusted_uid,
    )
    try:
        result = decode_production_distributed_capture_record(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor activation response is invalid"
        ) from exc
    if (
        not isinstance(result, ProductionNodeCaptureReady)
        or result.run_id != expected_run_id
        or result.job_id != activation.job_id
        or result.node_name != expected_node_name
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor activation response disagrees"
        )
    return result


def register_production_distributed_node_supervisor(
    *,
    socket_path: Path,
    registration: ProductionDistributedNodeActivationRequest,
    timeout_seconds: float = 30.0,
    trusted_uid: int = 0,
) -> None:
    """Bind one later local rank to live exact-scope collectors."""

    if registration.local_task_id < 1:
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor rank registration must identify a later rank"
        )
    payload = _exchange_supervisor_request(
        socket_path=socket_path,
        request=_registration_request(registration),
        timeout_seconds=timeout_seconds,
        trusted_uid=trusted_uid,
    )
    if payload != _canonical_request("rank-registered"):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor rank registration response is invalid"
        )


def _exchange_supervisor_request(
    *,
    socket_path: Path,
    request: bytes,
    timeout_seconds: float,
    trusted_uid: int,
) -> bytes:
    if (
        not isinstance(request, bytes)
        or not request
        or len(request) > _MAX_REQUEST_BYTES
        or not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not 0 < timeout_seconds <= 300
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor request inputs are invalid"
        )
    _safe_parent(socket_path, trusted_uid)
    try:
        metadata = socket_path.lstat()
    except OSError as exc:
        raise ProductionDistributedNodeSupervisorUnavailableError(
            "supervisor socket is unavailable"
        ) from exc
    if (
        not stat.S_ISSOCK(metadata.st_mode)
        or metadata.st_uid != trusted_uid
        or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    ):
        raise ProductionDistributedNodeSupervisorLinuxError(
            "supervisor socket is unsafe"
        )
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.settimeout(float(timeout_seconds))
        connection.connect(str(socket_path))
        connection.sendall(request)
        connection.shutdown(socket.SHUT_WR)
        payload = _receive(connection, _MAX_RESPONSE_BYTES)
    except (OSError, ValueError) as exc:
        raise ProductionDistributedNodeSupervisorUnavailableError(
            "supervisor request failed"
        ) from exc
    finally:
        connection.close()
    return payload
