"""Client contract for admitting and releasing one held native Slurm job."""

from __future__ import annotations

import hashlib
import json
import re
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol


PRODUCTION_NATIVE_SLURM_ADMISSION_REQUEST_SCHEMA_V02 = (
    "ambit.production-native-slurm-admission-request/v0.2"
)
PRODUCTION_NATIVE_SLURM_ADMISSION_RECEIPT_SCHEMA_V01 = (
    "ambit.production-native-slurm-admission-receipt/v0.1"
)
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_RESPONSE_BYTES = 64 * 1024


class ProductionNativeSlurmAdmissionError(RuntimeError):
    """Raised when a held job cannot be admitted exactly once."""


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise ProductionNativeSlurmAdmissionError(f"{field} is invalid")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ProductionNativeSlurmAdmissionError(f"{field} is invalid")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise ProductionNativeSlurmAdmissionError(f"{field} is invalid")


@dataclass(frozen=True)
class ProductionNativeSlurmAdmissionRequest:
    """Exact job and resource request registered before scheduler release."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    attempt_ordinal: int
    attempt_plan_sha256: str
    nodes: int
    mpi_ranks: int
    cpus_per_task: int
    memory_mib: int
    time_limit_seconds: int
    plan_created_at_utc: str
    schema_version: str = PRODUCTION_NATIVE_SLURM_ADMISSION_REQUEST_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NATIVE_SLURM_ADMISSION_REQUEST_SCHEMA_V02:
            raise ProductionNativeSlurmAdmissionError("request schema is unsupported")
        _token(self.run_id, "run_id")
        _token(self.cluster_name, "cluster_name")
        for field in (
            "job_id",
            "attempt_ordinal",
            "nodes",
            "mpi_ranks",
            "cpus_per_task",
            "memory_mib",
            "time_limit_seconds",
        ):
            _positive(getattr(self, field), field)
        if (
            isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
        ):
            raise ProductionNativeSlurmAdmissionError("step_number is invalid")
        _digest(self.attempt_plan_sha256, "attempt_plan_sha256")
        try:
            if not isinstance(self.plan_created_at_utc, str):
                raise ValueError("type")
            created = datetime.fromisoformat(
                self.plan_created_at_utc.removesuffix("Z") + "+00:00"
            )
        except (TypeError, ValueError) as exc:
            raise ProductionNativeSlurmAdmissionError(
                "plan_created_at_utc is invalid"
            ) from exc
        if (
            not self.plan_created_at_utc.endswith("Z")
            or created.tzinfo is None
            or created.utcoffset() != timezone.utc.utcoffset(created)
        ):
            raise ProductionNativeSlurmAdmissionError(
                "plan_created_at_utc is invalid"
            )
        if self.mpi_ranks < self.nodes or self.mpi_ranks % self.nodes != 0:
            raise ProductionNativeSlurmAdmissionError(
                "requested topology is not integral across nodes"
            )


@dataclass(frozen=True)
class ProductionNativeSlurmAdmissionReceipt:
    """Trusted acknowledgement that admission was sealed before release."""

    disposition: str
    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    request_sha256: str
    admission_sha256: str
    schema_version: str = PRODUCTION_NATIVE_SLURM_ADMISSION_RECEIPT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NATIVE_SLURM_ADMISSION_RECEIPT_SCHEMA_V01:
            raise ProductionNativeSlurmAdmissionError("receipt schema is unsupported")
        if self.disposition != "admitted-and-released":
            raise ProductionNativeSlurmAdmissionError("job was not admitted and released")
        _token(self.run_id, "run_id")
        _token(self.cluster_name, "cluster_name")
        _positive(self.job_id, "job_id")
        if (
            isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
        ):
            raise ProductionNativeSlurmAdmissionError("step_number is invalid")
        _digest(self.request_sha256, "request_sha256")
        _digest(self.admission_sha256, "admission_sha256")


def _canonical(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def encode_production_native_slurm_admission_request(
    value: ProductionNativeSlurmAdmissionRequest,
) -> bytes:
    """Encode one canonical request for the local trusted service."""

    if not isinstance(value, ProductionNativeSlurmAdmissionRequest):
        raise ProductionNativeSlurmAdmissionError("admission request is invalid")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "step_number": value.step_number,
            "attempt_ordinal": value.attempt_ordinal,
            "attempt_plan_sha256": value.attempt_plan_sha256,
            "nodes": value.nodes,
            "mpi_ranks": value.mpi_ranks,
            "cpus_per_task": value.cpus_per_task,
            "memory_mib": value.memory_mib,
            "time_limit_seconds": value.time_limit_seconds,
            "plan_created_at_utc": value.plan_created_at_utc,
        }
    )


def decode_production_native_slurm_admission_request(
    payload: bytes,
) -> ProductionNativeSlurmAdmissionRequest:
    """Decode one canonical request and reject alternate encodings."""

    try:
        document = json.loads(payload)
        value = ProductionNativeSlurmAdmissionRequest(**document)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeSlurmAdmissionError("admission request is invalid") from exc
    if encode_production_native_slurm_admission_request(value) != payload:
        raise ProductionNativeSlurmAdmissionError("admission request is not canonical")
    return value


def encode_production_native_slurm_admission_receipt(
    value: ProductionNativeSlurmAdmissionReceipt,
) -> bytes:
    """Encode one canonical trusted-service receipt."""

    if not isinstance(value, ProductionNativeSlurmAdmissionReceipt):
        raise ProductionNativeSlurmAdmissionError("admission receipt is invalid")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "disposition": value.disposition,
            "run_id": value.run_id,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "step_number": value.step_number,
            "request_sha256": value.request_sha256,
            "admission_sha256": value.admission_sha256,
        }
    )


def decode_production_native_slurm_admission_receipt(
    payload: bytes,
) -> ProductionNativeSlurmAdmissionReceipt:
    """Decode one canonical trusted-service receipt."""

    try:
        document = json.loads(payload)
        value = ProductionNativeSlurmAdmissionReceipt(**document)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeSlurmAdmissionError(
            "admission receipt is invalid"
        ) from exc
    if encode_production_native_slurm_admission_receipt(value) != payload:
        raise ProductionNativeSlurmAdmissionError(
            "admission receipt is not canonical"
        )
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


def request_production_native_slurm_admission(
    *,
    socket_path: Path,
    request: ProductionNativeSlurmAdmissionRequest,
    timeout_seconds: int,
    socket_factory: SocketFactory = _socket_factory,
) -> ProductionNativeSlurmAdmissionReceipt:
    """Send one event request; no files are polled by the submitted workload."""

    if not isinstance(socket_path, Path):
        raise ProductionNativeSlurmAdmissionError("admission socket path is invalid")
    pure = PurePosixPath(socket_path.as_posix())
    if (
        not pure.is_absolute()
        or pure.as_posix() != socket_path.as_posix()
        or ".." in pure.parts
        or isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or timeout_seconds < 1
        or timeout_seconds > 300
        or not callable(socket_factory)
    ):
        raise ProductionNativeSlurmAdmissionError("admission client inputs are invalid")
    payload = encode_production_native_slurm_admission_request(request)
    connection = socket_factory()
    response = bytearray()
    try:
        connection.settimeout(float(timeout_seconds))
        connection.connect(str(socket_path))
        connection.sendall(payload)
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                break
            response.extend(chunk)
            if len(response) > _MAX_RESPONSE_BYTES:
                raise ProductionNativeSlurmAdmissionError(
                    "admission response exceeds its bound"
                )
            if response.endswith(b"\n"):
                break
    except (OSError, TimeoutError) as exc:
        raise ProductionNativeSlurmAdmissionError(
            "trusted admission service is unavailable"
        ) from exc
    finally:
        connection.close()
    try:
        receipt = decode_production_native_slurm_admission_receipt(bytes(response))
    except (TypeError, ValueError, ProductionNativeSlurmAdmissionError) as exc:
        raise ProductionNativeSlurmAdmissionError(
            "admission response is invalid"
        ) from exc
    request_sha256 = hashlib.sha256(payload).hexdigest()
    if (
        receipt.run_id != request.run_id
        or receipt.cluster_name != request.cluster_name
        or receipt.job_id != request.job_id
        or receipt.step_number != request.step_number
        or receipt.request_sha256 != request_sha256
    ):
        raise ProductionNativeSlurmAdmissionError(
            "admission receipt identity disagrees with request"
        )
    return receipt
