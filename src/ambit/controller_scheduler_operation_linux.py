"""Durable ordinary-user gateway for controller scheduler operation evidence."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from .host_clock import HostClockSource, HostClockDomain, read_host_clock_ns
from .production_runtime_subject_linux import _process_start_ticks, ProductionRuntimeSubjectLinuxError
from .runtime_implementation_identity import require_loaded_module_source, RuntimeImplementationIdentityError
from .controller_scheduler_operation_normalizer import (
    normalize_controller_scheduler_operation,
)
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperation,
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.operation_records import DecisionSourceType, OperationRecord
from .storage.json_controller_scheduler_operation import (
    decode_controller_scheduler_operation,
    encode_controller_scheduler_operation,
)
from .storage.jsonl_canonical_records import encode_canonical_record


CONTROLLER_SCHEDULER_OPERATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation-provenance/v0.1"
)
_FILES = {
    "request.json",
    "observation.json",
    "stdout.raw",
    "stderr.raw",
    "operation.jsonl",
    "provenance.json",
    "SHA256SUMS",
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ControllerSchedulerOperationLinuxError(RuntimeError):
    """Raised when scheduler operation evidence cannot be safely completed."""


def _normalizer_payload(path: Path) -> bytes:
    payload = _read_regular(path, "normalizer")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.controller_scheduler_operation_normalizer", declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ControllerSchedulerOperationLinuxError("normalizer source disagrees with loaded implementation") from exc


@dataclass(frozen=True)
class ControllerSchedulerCommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes


class ControllerSchedulerOperationSystem(Protocol):
    def boottime_ns(self) -> int: ...

    def source_host(self) -> str: ...

    def boot_id(self) -> str: ...

    def parent_pid(self) -> int: ...

    def gateway_pid(self) -> int: ...

    def process_start_ticks(self, pid: int) -> int: ...

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> ControllerSchedulerCommandResult: ...


class _ProductionSystem:
    def boottime_ns(self) -> int:
        return read_host_clock_ns(HostClockSource.BOOTTIME)

    def source_host(self) -> str:
        return socket.gethostname()

    def boot_id(self) -> str:
        return Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()

    def parent_pid(self) -> int:
        return os.getppid()

    def gateway_pid(self) -> int:
        return os.getpid()

    def process_start_ticks(self, pid: int) -> int:
        try:
            result = _process_start_ticks(Path(f"/proc/{pid}/stat").read_bytes(), pid)
        except (OSError, ProductionRuntimeSubjectLinuxError) as exc:
            raise ControllerSchedulerOperationLinuxError(
                "controller process identity is unavailable"
            ) from exc
        if result < 1:
            raise ControllerSchedulerOperationLinuxError(
                "controller process identity is invalid"
            )
        return result

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> ControllerSchedulerCommandResult:
        try:
            completed = subprocess.run(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ControllerSchedulerOperationLinuxError(
                "scheduler command timed out"
            ) from exc
        return ControllerSchedulerCommandResult(
            completed.returncode,
            completed.stdout,
            completed.stderr,
        )


@dataclass(frozen=True)
class ControllerSchedulerOperationResult:
    destination: Path
    observation: ControllerSchedulerOperation
    operation: OperationRecord
    command_stdout: bytes
    command_stderr: bytes
    manifest_sha256: str


class SchedulerAttemptInventory(Protocol):
    def begin(self, request: ControllerSchedulerOperation, destination: Path) -> int: ...
    def complete(self, result: ControllerSchedulerOperationResult) -> None: ...


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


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


def _read_regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ControllerSchedulerOperationLinuxError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_size < 1 and not allow_empty)
            or before.st_size > _MAX_FILE_BYTES
        ):
            raise ControllerSchedulerOperationLinuxError(
                f"{field} must be a bounded regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after):
        raise ControllerSchedulerOperationLinuxError(
            f"{field} changed while being read"
        )
    return b"".join(chunks)


def _write_once(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _command(path: Path, digest: str, operation: ControllerSchedulerOperationKind) -> None:
    command = Path(path)
    try:
        metadata = command.lstat()
    except OSError as exc:
        raise ControllerSchedulerOperationLinuxError(
            "scheduler command must be an absolute executable file"
        ) from exc
    if (
        not command.is_absolute()
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or not os.access(command, os.X_OK)
    ):
        raise ControllerSchedulerOperationLinuxError(
            "scheduler command must be an absolute executable file"
        )
    roles = {
        ControllerSchedulerOperationKind.SUBMIT: {"sbatch"},
        ControllerSchedulerOperationKind.QUERY: {"scontrol", "sacct", "squeue"},
        ControllerSchedulerOperationKind.CANCEL: {"scancel"},
    }
    if command.name not in roles[operation]:
        raise ControllerSchedulerOperationLinuxError(
            "scheduler command role disagrees with operation"
        )
    observed = _sha256(_read_regular(command, "scheduler command"))
    if observed != digest:
        raise ControllerSchedulerOperationLinuxError(
            "scheduler command digest disagrees"
        )


def _request_from_completion(
    value: ControllerSchedulerOperation,
) -> ControllerSchedulerOperation:
    return replace(
        value,
        finished_monotonic_ns=None,
        outcome=ControllerSchedulerOperationOutcome.UNKNOWN,
        exit_code=None,
        stdout_size_bytes=None,
        stdout_sha256=None,
        stderr_size_bytes=None,
        stderr_sha256=None,
        claimed_submitted_job_id=None,
    )


def _provenance(
    *,
    request: bytes,
    observation: bytes,
    stdout: bytes,
    stderr: bytes,
    operation: bytes,
    normalizer: bytes,
    run_id: str,
    operation_id: str,
) -> bytes:
    return _canonical(
        {
            "schema_version": CONTROLLER_SCHEDULER_OPERATION_PROVENANCE_SCHEMA_V01,
            "run_id": run_id,
            "operation_id": operation_id,
            "request_sha256": _sha256(request),
            "observation_sha256": _sha256(observation),
            "stdout_sha256": _sha256(stdout),
            "stderr_sha256": _sha256(stderr),
            "operation_sha256": _sha256(operation),
            "normalizer_sha256": _sha256(normalizer),
        }
    )


def _submitted_job_id(stdout: bytes) -> int:
    try:
        token = stdout.decode("ascii", errors="strict").strip().split(";", 1)[0]
    except UnicodeDecodeError as exc:
        raise ControllerSchedulerOperationLinuxError(
            "successful submission returned a non-ASCII job claim"
        ) from exc
    if not token.isdigit() or int(token) < 1:
        raise ControllerSchedulerOperationLinuxError(
            "successful submission returned an invalid job claim"
        )
    return int(token)


def execute_controller_scheduler_operation(
    *,
    run_id: str,
    operation_id: str,
    source_sequence: int,
    decision_source_type: DecisionSourceType,
    decision_source_identity: str,
    operation: ControllerSchedulerOperationKind,
    scheduler_cluster: str,
    target_job_id: int | None,
    command_path: Path,
    command_sha256: str,
    argv: tuple[str, ...],
    destination: Path,
    normalizer_path: Path,
    timeout_seconds: int = 30,
    system: ControllerSchedulerOperationSystem | None = None,
    inventory: SchedulerAttemptInventory | None = None,
) -> ControllerSchedulerOperationResult:
    """Execute one scheduler command after durably recording its attempt."""

    if not isinstance(operation, ControllerSchedulerOperationKind):
        raise ControllerSchedulerOperationLinuxError("scheduler operation is invalid")
    if not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool) or timeout_seconds < 1:
        raise ControllerSchedulerOperationLinuxError("timeout_seconds must be positive")
    command = Path(command_path)
    _command(command, command_sha256, operation)
    if not argv or argv[0] != str(command):
        raise ControllerSchedulerOperationLinuxError(
            "scheduler argv must begin with the exact command path"
        )
    if operation is ControllerSchedulerOperationKind.SUBMIT and "--parsable" not in argv:
        raise ControllerSchedulerOperationLinuxError(
            "scheduler submission requires --parsable"
        )
    normalizer_payload = _normalizer_payload(Path(normalizer_path))
    final = Path(destination)
    partial = final.with_name(final.name + ".partial")
    if not final.is_absolute() or final.parent.is_symlink() or not final.parent.is_dir():
        raise ControllerSchedulerOperationLinuxError(
            "destination must have an existing absolute real parent"
        )
    if final.exists() or final.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(final if final.exists() else partial)
    runtime = system or _ProductionSystem()
    parent_pid = runtime.parent_pid()
    parent_start_ticks = runtime.process_start_ticks(parent_pid)
    gateway_pid = runtime.gateway_pid()
    gateway_start_ticks = runtime.process_start_ticks(gateway_pid)
    boot_id = runtime.boot_id()
    source_host = runtime.source_host()
    started = runtime.boottime_ns()
    request = ControllerSchedulerOperation(
        run_id=run_id,
        operation_id=operation_id,
        source_sequence=source_sequence,
        source_host=source_host,
        boot_id=boot_id,
        clock_domain_id=HostClockDomain(source_host, boot_id, HostClockSource.BOOTTIME).domain_id,
        controller_pid=parent_pid,
        controller_process_start_ticks=parent_start_ticks,
        controller_observed_identity=(
            f"linux-process:{boot_id}:{parent_pid}:{parent_start_ticks}"
        ),
        gateway_pid=gateway_pid,
        gateway_process_start_ticks=gateway_start_ticks,
        gateway_observed_identity=(
            f"linux-process:{boot_id}:{gateway_pid}:{gateway_start_ticks}"
        ),
        decision_source_type=decision_source_type,
        decision_source_identity=decision_source_identity,
        operation=operation,
        scheduler_cluster=scheduler_cluster,
        target_job_id=target_job_id,
        command_path=str(command),
        command_sha256=command_sha256,
        argv=argv,
        started_monotonic_ns=started,
        finished_monotonic_ns=None,
        outcome=ControllerSchedulerOperationOutcome.UNKNOWN,
        exit_code=None,
        stdout_size_bytes=None,
        stdout_sha256=None,
        stderr_size_bytes=None,
        stderr_sha256=None,
        claimed_submitted_job_id=None,
    )
    if inventory is not None:
        sequence = inventory.begin(request, final)
        if type(sequence) is not int or sequence < 1:
            raise ControllerSchedulerOperationLinuxError('trusted scheduler inventory sequence is invalid')
        request = replace(request, source_sequence=sequence)
    partial.mkdir(mode=0o700)
    request_payload = encode_controller_scheduler_operation(request)
    _write_once(partial / "request.json", request_payload)
    result = runtime.run(argv, timeout_seconds)
    if (
        not isinstance(result.returncode, int)
        or isinstance(result.returncode, bool)
        or not isinstance(result.stdout, bytes)
        or not isinstance(result.stderr, bytes)
    ):
        raise ControllerSchedulerOperationLinuxError(
            "scheduler command result is invalid"
        )
    _write_once(partial / "stdout.raw", result.stdout)
    _write_once(partial / "stderr.raw", result.stderr)
    if (
        runtime.boot_id() != boot_id
        or runtime.process_start_ticks(parent_pid) != parent_start_ticks
        or runtime.process_start_ticks(gateway_pid) != gateway_start_ticks
    ):
        raise ControllerSchedulerOperationLinuxError(
            "controller or gateway process identity changed during the operation"
        )
    submitted_job_id = None
    if operation is ControllerSchedulerOperationKind.SUBMIT and result.returncode == 0:
        submitted_job_id = _submitted_job_id(result.stdout)
    completed = replace(
        request,
        finished_monotonic_ns=runtime.boottime_ns(),
        outcome=(
            ControllerSchedulerOperationOutcome.SUCCEEDED
            if result.returncode == 0
            else ControllerSchedulerOperationOutcome.FAILED
        ),
        exit_code=result.returncode,
        stdout_size_bytes=len(result.stdout),
        stdout_sha256=_sha256(result.stdout),
        stderr_size_bytes=len(result.stderr),
        stderr_sha256=_sha256(result.stderr),
        claimed_submitted_job_id=submitted_job_id,
    )
    observation_payload = encode_controller_scheduler_operation(completed)
    _write_once(partial / "observation.json", observation_payload)
    canonical_operation = normalize_controller_scheduler_operation(
        completed,
        artifact_id="controller-scheduler-operation",
    )
    operation_payload = encode_canonical_record(canonical_operation)
    _write_once(partial / "operation.jsonl", operation_payload)
    provenance_payload = _provenance(
        request=request_payload,
        observation=observation_payload,
        stdout=result.stdout,
        stderr=result.stderr,
        operation=operation_payload,
        normalizer=normalizer_payload,
        run_id=run_id,
        operation_id=operation_id,
    )
    _write_once(partial / "provenance.json", provenance_payload)
    payloads = {
        "request.json": request_payload,
        "observation.json": observation_payload,
        "stdout.raw": result.stdout,
        "stderr.raw": result.stderr,
        "operation.jsonl": operation_payload,
        "provenance.json": provenance_payload,
    }
    manifest_payload = _manifest(payloads)
    _write_once(partial / "SHA256SUMS", manifest_payload, 0o400)
    verified = verify_controller_scheduler_operation_package(
        partial,
        normalizer_path=normalizer_path,
    )
    directory_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory_descriptor)
    finally:
        os.close(directory_descriptor)
    os.rename(partial, final)
    parent_descriptor = os.open(final.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(parent_descriptor)
    finally:
        os.close(parent_descriptor)
    completed_result = replace(verified, destination=final)
    if inventory is not None:
        inventory.complete(completed_result)
    return completed_result


def verify_controller_scheduler_operation_package(
    directory: Path, *, normalizer_path: Path
) -> ControllerSchedulerOperationResult:
    """Recompute a completed controller scheduler operation from raw bytes."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ControllerSchedulerOperationLinuxError(
            "operation package root must be an absolute real directory"
        )
    try:
        entries = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise ControllerSchedulerOperationLinuxError(
            "operation package cannot be listed"
        ) from exc
    if entries != _FILES:
        raise ControllerSchedulerOperationLinuxError(
            "operation package file set is invalid"
        )
    payloads = {
        name: _read_regular(
            root / name,
            name,
            allow_empty=name in {"stdout.raw", "stderr.raw"},
        )
        for name in sorted(_FILES - {"SHA256SUMS"})
    }
    manifest_payload = _read_regular(root / "SHA256SUMS", "SHA256SUMS")
    if manifest_payload != _manifest(payloads):
        raise ControllerSchedulerOperationLinuxError(
            "operation package checksum manifest disagrees"
        )
    try:
        request = decode_controller_scheduler_operation(payloads["request.json"])
        observation = decode_controller_scheduler_operation(
            payloads["observation.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ControllerSchedulerOperationLinuxError(
            "operation package source is invalid"
        ) from exc
    if _request_from_completion(observation) != request:
        raise ControllerSchedulerOperationLinuxError(
            "operation request and completion disagree"
        )
    stdout = payloads["stdout.raw"]
    stderr = payloads["stderr.raw"]
    if (
        observation.stdout_size_bytes != len(stdout)
        or observation.stdout_sha256 != _sha256(stdout)
        or observation.stderr_size_bytes != len(stderr)
        or observation.stderr_sha256 != _sha256(stderr)
    ):
        raise ControllerSchedulerOperationLinuxError(
            "operation output binding disagrees"
        )
    canonical_operation = normalize_controller_scheduler_operation(
        observation,
        artifact_id="controller-scheduler-operation",
    )
    operation_payload = encode_canonical_record(canonical_operation)
    if payloads["operation.jsonl"] != operation_payload:
        raise ControllerSchedulerOperationLinuxError(
            "canonical operation replay disagrees"
        )
    normalizer_payload = _normalizer_payload(Path(normalizer_path))
    expected_provenance = _provenance(
        request=payloads["request.json"],
        observation=payloads["observation.json"],
        stdout=stdout,
        stderr=stderr,
        operation=operation_payload,
        normalizer=normalizer_payload,
        run_id=observation.run_id,
        operation_id=observation.operation_id,
    )
    if payloads["provenance.json"] != expected_provenance:
        raise ControllerSchedulerOperationLinuxError(
            "operation provenance replay disagrees"
        )
    return ControllerSchedulerOperationResult(
        destination=root,
        observation=observation,
        operation=canonical_operation,
        command_stdout=stdout,
        command_stderr=stderr,
        manifest_sha256=_sha256(manifest_payload),
    )
