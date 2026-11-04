"""Root-local event client used by the native SPANK helper."""

from __future__ import annotations

import json
import re
import socket
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal
from .storage.json_production_distributed_capture import (
    ProductionDistributedCaptureDecodeError,
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_record,
)


PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V04 = (
    "ambit.production-native-launch-client-request/v0.4"
)
PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V05 = (
    "ambit.production-native-launch-client-request/v0.5"
)
PRODUCTION_NATIVE_JOB_FINALIZATION_REQUEST_SCHEMA_V01 = (
    "ambit.production-native-job-finalization-request/v0.1"
)
_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]{0,127}$")
_ACTIONS = frozenset(
    {"probe", "ready", "register", "authorize", "released", "finalize"}
)
_MAX_RESPONSE_BYTES = 64 * 1024


class ProductionNativeLaunchClientError(RuntimeError):
    """Raised when the local trusted node service does not answer exactly."""


@dataclass(frozen=True)
class ProductionNativeJobFinalizationRequest:
    """Allocation-terminal fallback without a fabricated Slurm step ID."""

    run_id: str
    attempt_ordinal: int
    job_id: int
    action: str = "finalize-job"
    schema_version: str = (
        PRODUCTION_NATIVE_JOB_FINALIZATION_REQUEST_SCHEMA_V01
    )

    def __post_init__(self) -> None:
        if (
            self.schema_version
            != PRODUCTION_NATIVE_JOB_FINALIZATION_REQUEST_SCHEMA_V01
            or self.action != "finalize-job"
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or isinstance(self.attempt_ordinal, bool)
            or not isinstance(self.attempt_ordinal, int)
            or self.attempt_ordinal < 1
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
        ):
            raise ProductionNativeLaunchClientError(
                "job finalization request is invalid"
            )


def encode_production_native_job_finalization_request(
    value: ProductionNativeJobFinalizationRequest,
) -> bytes:
    if not isinstance(value, ProductionNativeJobFinalizationRequest):
        raise ProductionNativeLaunchClientError(
            "job finalization request is invalid"
        )
    return (
        json.dumps(
            {
                "action": value.action,
                "attempt_ordinal": value.attempt_ordinal,
                "job_id": value.job_id,
                "run_id": value.run_id,
                "schema_version": value.schema_version,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_production_native_job_finalization_request(
    payload: bytes,
) -> ProductionNativeJobFinalizationRequest:
    try:
        document = json.loads(payload)
        value = ProductionNativeJobFinalizationRequest(
            action=document["action"],
            attempt_ordinal=document["attempt_ordinal"],
            job_id=document["job_id"],
            run_id=document["run_id"],
            schema_version=document["schema_version"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeLaunchClientError(
            "job finalization request is invalid"
        ) from exc
    if encode_production_native_job_finalization_request(value) != payload:
        raise ProductionNativeLaunchClientError(
            "job finalization request is noncanonical"
        )
    return value


@dataclass(frozen=True)
class ProductionNativeLaunchClientRequest:
    """One scheduler callback delivered over the root-local Unix socket."""

    action: str
    run_id: str
    attempt_ordinal: int
    job_id: int
    step_number: int
    global_task_id: int | None = None
    local_task_id: int | None = None
    task_pid: int | None = None
    callback_monotonic_ns: int | None = None
    released_monotonic_ns: int | None = None
    job_argv: tuple[str, ...] | None = None
    terminal: ProductionNodeCaptureTerminal | None = None
    schema_version: str = PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V04

    def __post_init__(self) -> None:
        if (
            self.job_argv is not None
            and self.schema_version
            == PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V04
        ):
            object.__setattr__(
                self,
                "schema_version",
                PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V05,
            )
        if (
            self.schema_version not in {
                PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V04,
                PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V05,
            }
            or self.action not in _ACTIONS
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or isinstance(self.attempt_ordinal, bool)
            or not isinstance(self.attempt_ordinal, int)
            or self.attempt_ordinal < 1
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
        ):
            raise ProductionNativeLaunchClientError("client request is invalid")
        if self.schema_version == PRODUCTION_NATIVE_LAUNCH_CLIENT_REQUEST_SCHEMA_V05:
            if (
                self.action != "authorize"
                or not isinstance(self.job_argv, tuple)
                or not 1 <= len(self.job_argv) <= 256
                or any(
                    not isinstance(item, str)
                    or not item
                    or "\x00" in item
                    for item in self.job_argv
                )
                or sum(len(item.encode("utf-8")) + 1 for item in self.job_argv)
                > 64 * 1024
            ):
                raise ProductionNativeLaunchClientError(
                    "observed job argv is invalid"
                )
        elif self.job_argv is not None:
            raise ProductionNativeLaunchClientError(
                "legacy client request contains job argv"
            )
        task_values = (
            self.global_task_id,
            self.local_task_id,
            self.task_pid,
            self.callback_monotonic_ns,
            self.released_monotonic_ns,
        )
        if self.action in {"probe", "ready", "finalize"}:
            if any(value is not None for value in task_values):
                raise ProductionNativeLaunchClientError(
                    "non-task request contains task identity"
                )
            if self.action == "finalize":
                if self.terminal is not None and not isinstance(
                    self.terminal, ProductionNodeCaptureTerminal
                ):
                    raise ProductionNativeLaunchClientError(
                        "terminal record is invalid"
                    )
                if self.terminal is not None and (
                    self.terminal.job_id != self.job_id
                    or self.terminal.run_id != self.run_id
                ):
                    raise ProductionNativeLaunchClientError(
                        "terminal record disagrees with request"
                    )
            elif self.terminal is not None:
                raise ProductionNativeLaunchClientError(
                    "nonterminal request contains terminal evidence"
                )
        elif self.action in {"register", "authorize"} and (
            any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in task_values[:4]
            )
            or self.global_task_id < 0  # type: ignore[operator]
            or self.local_task_id < 0  # type: ignore[operator]
            or self.task_pid < 1  # type: ignore[operator]
            or self.callback_monotonic_ns < 1  # type: ignore[operator]
            or self.released_monotonic_ns is not None
        ):
            raise ProductionNativeLaunchClientError(
                "task request identity is invalid"
            )
        elif self.action == "released" and (
            any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in (
                    self.global_task_id,
                    self.local_task_id,
                    self.task_pid,
                    self.released_monotonic_ns,
                )
            )
            or self.global_task_id < 0  # type: ignore[operator]
            or self.local_task_id < 0  # type: ignore[operator]
            or self.task_pid < 1  # type: ignore[operator]
            or self.released_monotonic_ns < 1  # type: ignore[operator]
            or self.callback_monotonic_ns is not None
        ):
            raise ProductionNativeLaunchClientError(
                "release request identity is invalid"
            )
        elif self.terminal is not None:
            raise ProductionNativeLaunchClientError(
                "task request contains terminal evidence"
            )


def encode_production_native_launch_client_request(
    value: ProductionNativeLaunchClientRequest,
) -> bytes:
    if not isinstance(value, ProductionNativeLaunchClientRequest):
        raise ProductionNativeLaunchClientError("client request is invalid")
    document = {
        "schema_version": value.schema_version,
        "action": value.action,
        "run_id": value.run_id,
        "attempt_ordinal": value.attempt_ordinal,
        "job_id": value.job_id,
        "step_number": value.step_number,
    }
    if value.action in {"register", "authorize"}:
        document.update(
            {
                "global_task_id": value.global_task_id,
                "local_task_id": value.local_task_id,
                "task_pid": value.task_pid,
                "callback_monotonic_ns": value.callback_monotonic_ns,
            }
        )
        if value.job_argv is not None:
            document["job_argv"] = list(value.job_argv)
    elif value.action == "released":
        document.update(
            {
                "global_task_id": value.global_task_id,
                "local_task_id": value.local_task_id,
                "task_pid": value.task_pid,
                "released_monotonic_ns": value.released_monotonic_ns,
            }
        )
    elif value.action == "finalize" and value.terminal is not None:
        document["terminal"] = json.loads(
            encode_production_distributed_capture_record(value.terminal)
        )
    return (
        json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def decode_production_native_launch_client_request(
    payload: bytes,
) -> ProductionNativeLaunchClientRequest:
    """Decode only an exact canonical callback request."""

    try:
        document = json.loads(payload)
        terminal = None
        if "terminal" in document:
            terminal_payload = (
                json.dumps(
                    document["terminal"],
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            ).encode("utf-8")
            decoded = decode_production_distributed_capture_record(
                terminal_payload
            )
            if not isinstance(decoded, ProductionNodeCaptureTerminal):
                raise ValueError("terminal")
            terminal = decoded
        value = ProductionNativeLaunchClientRequest(
            action=document["action"],
            run_id=document["run_id"],
            attempt_ordinal=document["attempt_ordinal"],
            job_id=document["job_id"],
            step_number=document["step_number"],
            global_task_id=document.get("global_task_id"),
            local_task_id=document.get("local_task_id"),
            task_pid=document.get("task_pid"),
            callback_monotonic_ns=document.get("callback_monotonic_ns"),
            released_monotonic_ns=document.get("released_monotonic_ns"),
            job_argv=(
                tuple(document["job_argv"])
                if "job_argv" in document
                else None
            ),
            terminal=terminal,
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        ProductionDistributedCaptureDecodeError,
    ) as exc:
        raise ProductionNativeLaunchClientError("client request is invalid") from exc
    if encode_production_native_launch_client_request(value) != payload:
        raise ProductionNativeLaunchClientError("client request is noncanonical")
    return value


class _Socket(Protocol):
    def settimeout(self, value: float) -> None: ...
    def connect(self, address: str) -> None: ...
    def sendall(self, payload: bytes) -> None: ...
    def recv(self, size: int) -> bytes: ...
    def close(self) -> None: ...


SocketFactory = Callable[[], _Socket]


def _socket_factory() -> _Socket:
    return socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)


def request_production_native_launch_service(
    *,
    socket_path: Path,
    request: ProductionNativeLaunchClientRequest,
    timeout_seconds: int,
    socket_factory: SocketFactory = _socket_factory,
) -> dict[str, object]:
    """Deliver one callback and block on the service's event response."""

    if not isinstance(socket_path, Path):
        raise ProductionNativeLaunchClientError("event socket is invalid")
    pure = PurePosixPath(socket_path.as_posix())
    if (
        not pure.is_absolute()
        or pure.as_posix() != socket_path.as_posix()
        or ".." in pure.parts
        or isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= 300
    ):
        raise ProductionNativeLaunchClientError("event socket is invalid")
    connection = socket_factory()
    response = bytearray()
    try:
        connection.settimeout(float(timeout_seconds))
        connection.connect(str(socket_path))
        connection.sendall(encode_production_native_launch_client_request(request))
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                break
            response.extend(chunk)
            if len(response) > _MAX_RESPONSE_BYTES:
                raise ProductionNativeLaunchClientError("response exceeds its bound")
            if response.endswith(b"\n"):
                break
    except (OSError, TimeoutError) as exc:
        raise ProductionNativeLaunchClientError(
            "native launch service is unavailable"
        ) from exc
    finally:
        connection.close()
    try:
        document = json.loads(response)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeLaunchClientError("response is invalid") from exc
    if (
        not isinstance(document, dict)
        or document.get("verification") != "pass"
        or set(document) != {"disposition", "verification"}
    ):
        raise ProductionNativeLaunchClientError("response is invalid")
    return document


def request_production_native_job_finalization_service(
    *,
    socket_path: Path,
    request: ProductionNativeJobFinalizationRequest,
    timeout_seconds: int,
    socket_factory: SocketFactory = _socket_factory,
) -> dict[str, object]:
    """Deliver one allocation-terminal fallback to the root-local service."""

    if not isinstance(socket_path, Path):
        raise ProductionNativeLaunchClientError("event socket is invalid")
    pure = PurePosixPath(socket_path.as_posix())
    if (
        not pure.is_absolute()
        or pure.as_posix() != socket_path.as_posix()
        or ".." in pure.parts
        or isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= 300
    ):
        raise ProductionNativeLaunchClientError("event socket is invalid")
    connection = socket_factory()
    response = bytearray()
    try:
        connection.settimeout(float(timeout_seconds))
        connection.connect(str(socket_path))
        connection.sendall(
            encode_production_native_job_finalization_request(request)
        )
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                break
            response.extend(chunk)
            if len(response) > _MAX_RESPONSE_BYTES:
                raise ProductionNativeLaunchClientError(
                    "response exceeds its bound"
                )
            if response.endswith(b"\n"):
                break
    except (OSError, TimeoutError) as exc:
        raise ProductionNativeLaunchClientError(
            "native launch service is unavailable"
        ) from exc
    finally:
        connection.close()
    try:
        document = json.loads(response)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeLaunchClientError("response is invalid") from exc
    if (
        not isinstance(document, dict)
        or document.get("verification") != "pass"
        or set(document) != {"disposition", "verification"}
    ):
        raise ProductionNativeLaunchClientError("response is invalid")
    return document
