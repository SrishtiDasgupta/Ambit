"""Own the paired permission and successful-exec authority producers."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .schemas.trusted_executable_handoff import (
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from .schemas.trusted_successful_exec import (
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecStatus,
    TrustedSuccessfulExecTerminal,
)
from .storage.json_trusted_executable_handoff import (
    decode_trusted_executable_handoff_stream,
)
from .storage.json_trusted_successful_exec import (
    decode_trusted_successful_exec_stream,
)


TRUSTED_EXECUTABLE_AUTHORITY_CAPTURE_SCHEMA_V01 = (
    "ambit.trusted-executable-authority-capture/v0.1"
)
TRUSTED_EXECUTABLE_AUTHORITY_PROVENANCE_SCHEMA_V01 = (
    "ambit.trusted-executable-authority-runtime-provenance/v0.1"
)
TRUSTED_EXECUTABLE_AUTHORITY_PROVENANCE_SCHEMA_V02 = "ambit.trusted-executable-authority-runtime-provenance/v0.2"
TRUSTED_SUCCESSFUL_EXEC_RING_CAPACITY_BYTES_V01 = 1_048_576
TRUSTED_EXECUTABLE_POLL_MILLISECONDS_V01 = 25
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_TRUST_DOMAIN = re.compile(r"^[a-z][a-z0-9._:-]*$")
_EXPECTED_FILES = frozenset(
    {
        "handoff.stderr",
        "handoff.jsonl",
        "successful-exec.stderr",
        "successful-exec.jsonl",
        "runtime-provenance.json",
    }
)


class TrustedExecutableAuthorityRuntimeError(RuntimeError):
    """Raised when executable authority evidence cannot remain complete."""


@dataclass(frozen=True)
class TrustedExecutableAuthorityRuntimeTemplate:
    """Immutable profile inputs resolved against one live job scope."""

    handoff_collector: Path
    successful_exec_collector: Path
    successful_exec_bpf: Path
    watched_mounts: tuple[Path, ...]
    trust_domain: str
    output_relative_path: str

    def __post_init__(self) -> None:
        relative = Path(self.output_relative_path)
        if (
            any(
                not isinstance(path, Path)
                or not path.is_absolute()
                or path == Path("/")
                or ".." in path.parts
                for path in (
                    self.handoff_collector,
                    self.successful_exec_collector,
                    self.successful_exec_bpf,
                )
            )
            or not isinstance(self.watched_mounts, tuple)
            or not self.watched_mounts
            or tuple(sorted(set(self.watched_mounts))) != self.watched_mounts
            or any(
                not isinstance(path, Path)
                or not path.is_absolute()
                or ".." in path.parts
                for path in self.watched_mounts
            )
            or not isinstance(self.trust_domain, str)
            or _TRUST_DOMAIN.fullmatch(self.trust_domain) is None
            or not isinstance(self.output_relative_path, str)
            or relative.is_absolute()
            or not relative.parts
            or ".." in relative.parts
            or relative.as_posix() != self.output_relative_path
        ):
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority runtime template is invalid"
            )


@dataclass(frozen=True)
class TrustedExecutableAuthorityRuntimeConfiguration:
    run_id: str
    output_directory: Path
    source_host: str
    boot_id: str
    target_cgroup: Path
    target_cgroup_id: int
    handoff_collector: Path
    successful_exec_collector: Path
    successful_exec_bpf: Path
    watched_mounts: tuple[Path, ...]
    trust_domain: str
    readiness_timeout_seconds: int
    stop_timeout_seconds: int
    ring_capacity_bytes: int = TRUSTED_SUCCESSFUL_EXEC_RING_CAPACITY_BYTES_V01
    poll_milliseconds: int = TRUSTED_EXECUTABLE_POLL_MILLISECONDS_V01
    mark_scope: str = "mount"

    def validate(self) -> None:
        if self.mark_scope not in ('mount', 'filesystem'):
            raise TrustedExecutableAuthorityRuntimeError("executable authority watch scope is invalid")
        try:
            canonical_boot_id = str(uuid.UUID(self.boot_id)) == self.boot_id
        except (AttributeError, TypeError, ValueError):
            canonical_boot_id = False
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise TrustedExecutableAuthorityRuntimeError("run ID is invalid")
        if any(
            not isinstance(value, str)
            or not value
            or not value.isascii()
            or any(character.isspace() for character in value)
            for value in (self.source_host, self.boot_id, self.trust_domain)
        ) or not canonical_boot_id or _TRUST_DOMAIN.fullmatch(self.trust_domain) is None:
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority identity is invalid"
            )
        for name in (
            "output_directory",
            "target_cgroup",
            "handoff_collector",
            "successful_exec_collector",
            "successful_exec_bpf",
        ):
            value = getattr(self, name)
            if (
                not isinstance(value, Path)
                or not value.is_absolute()
                or value == Path("/")
                or ".." in value.parts
            ):
                raise TrustedExecutableAuthorityRuntimeError(f"{name} is invalid")
        if (
            not isinstance(self.watched_mounts, tuple)
            or not self.watched_mounts
            or tuple(sorted(set(self.watched_mounts))) != self.watched_mounts
            or any(
                not isinstance(path, Path)
                or not path.is_absolute()
                or ".." in path.parts
                for path in self.watched_mounts
            )
        ):
            raise TrustedExecutableAuthorityRuntimeError(
                "watched mounts are invalid"
            )
        if (
            isinstance(self.target_cgroup_id, bool)
            or not isinstance(self.target_cgroup_id, int)
            or not 1 <= self.target_cgroup_id <= (1 << 64) - 1
            or self.ring_capacity_bytes
            != TRUSTED_SUCCESSFUL_EXEC_RING_CAPACITY_BYTES_V01
            or self.poll_milliseconds != TRUSTED_EXECUTABLE_POLL_MILLISECONDS_V01
        ):
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority operating point is invalid"
            )
        for name in ("readiness_timeout_seconds", "stop_timeout_seconds"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 3_600
            ):
                raise TrustedExecutableAuthorityRuntimeError(f"{name} is invalid")


@dataclass(frozen=True)
class TrustedExecutableAuthorityLaunchRequest:
    configuration: TrustedExecutableAuthorityRuntimeConfiguration
    producer_instance_id: str
    handoff_partial: Path
    handoff_final: Path
    handoff_stderr: Path
    successful_exec_partial_name: str
    successful_exec_final_name: str
    successful_exec_stderr: Path


class TrustedExecutableAuthorityHandle(Protocol):
    """Opaque handle owning both live authority producers."""


class TrustedExecutableAuthoritySystem(Protocol):
    def cgroup_id(self, path: Path) -> int: ...
    def start(
        self, request: TrustedExecutableAuthorityLaunchRequest
    ) -> TrustedExecutableAuthorityHandle: ...
    def wait_ready(
        self, handle: TrustedExecutableAuthorityHandle, timeout_seconds: int
    ) -> None: ...
    def request_stop(self, handle: TrustedExecutableAuthorityHandle) -> None: ...
    def wait_stopped(
        self, handle: TrustedExecutableAuthorityHandle, timeout_seconds: int
    ) -> tuple[int, int]: ...


@dataclass(frozen=True)
class TrustedExecutableAuthorityRuntimeResult:
    output_directory: Path
    run_id: str
    collector_exit_codes: tuple[int, int]
    manifest_sha256: str
    handoff_observations: int
    successful_exec_observations: int


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def _digest_file(path: Path) -> str:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        digest = hashlib.sha256()
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableAuthorityRuntimeError(
            f"runtime input is unavailable: {path}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_nlink,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after):
        raise TrustedExecutableAuthorityRuntimeError(
            f"runtime input changed while hashed: {path}"
        )
    return digest.hexdigest()


def _publish(path: Path, payload: bytes, mode: int = 0o400) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _binding(path: Path) -> dict[str, object]:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        digest = hashlib.sha256()
        size = 0
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
            size += len(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableAuthorityRuntimeError(
            f"authority artifact is unavailable: {path.name}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_nlink,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or size != before.st_size:
        raise TrustedExecutableAuthorityRuntimeError(
            f"authority artifact changed while hashed: {path.name}"
        )
    return {"name": path.name, "sha256": digest.hexdigest(), "size_bytes": size}


def _read_stable_file(path: Path) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = bytearray()
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            payload.extend(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableAuthorityRuntimeError(
            f"authority artifact is unavailable: {path.name}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_nlink,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise TrustedExecutableAuthorityRuntimeError(
            f"authority artifact changed while read: {path.name}"
        )
    return bytes(payload)


def _rename(partial: Path, destination: Path) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    os.rename(partial, destination)


def _retain_failure(
    partial: Path,
    destination: Path,
    run_id: str,
    code: str,
    detail: str,
) -> None:
    _publish(
        partial / "runtime-failure.json",
        _canonical(
            {
                "schema_version": "ambit.trusted-executable-authority-failure/v0.1",
                "run_id": run_id,
                "failure_code": code,
                "detail": detail,
            }
        ),
    )
    _publish(partial / "runtime-failure-manifest.json", _canonical({
        "schema_version": "ambit.trusted-executable-authority-failure-manifest/v0.1", "run_id": run_id,
        "files": [_binding(path) for path in sorted(partial.iterdir()) if path.is_file()]}))
    _rename(partial, destination)


@dataclass
class TrustedExecutableAuthorityRuntimeSession:
    configuration: TrustedExecutableAuthorityRuntimeConfiguration
    system: TrustedExecutableAuthoritySystem
    partial_directory: Path
    handle: TrustedExecutableAuthorityHandle
    producer_instance_id: str
    _finished: bool = field(default=False, init=False)

    @property
    def is_active(self) -> bool:
        return not self._finished

    def _stop(self) -> tuple[int, int]:
        self.system.request_stop(self.handle)
        return self.system.wait_stopped(
            self.handle, self.configuration.stop_timeout_seconds
        )

    def stop(self) -> TrustedExecutableAuthorityRuntimeResult:
        if self._finished:
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority session is already terminal"
            )
        self._finished = True
        try:
            exit_codes = self._stop()
            if exit_codes != (0, 0):
                raise TrustedExecutableAuthorityRuntimeError(
                    f"collector exit codes are invalid: {exit_codes!r}"
                )
            if {path.name for path in self.partial_directory.iterdir()} != _EXPECTED_FILES:
                raise TrustedExecutableAuthorityRuntimeError(
                    "executable authority artifact set is incomplete"
                )
            handoff = decode_trusted_executable_handoff_stream(
                _read_stable_file(self.partial_directory / "handoff.jsonl")
            )
            successful = decode_trusted_successful_exec_stream(
                _read_stable_file(self.partial_directory / "successful-exec.jsonl")
            )
            handoff_context = handoff[0]
            successful_context = successful[0]
            handoff_terminal = handoff[-1]
            successful_terminal = successful[-1]
            if (
                not isinstance(handoff_context, TrustedExecutableHandoffContext)
                or not isinstance(successful_context, TrustedSuccessfulExecContext)
                or handoff_context.run_id != self.configuration.run_id
                or successful_context.run_id != self.configuration.run_id
                or handoff_context.source_host != self.configuration.source_host
                or successful_context.source_host != self.configuration.source_host
                or handoff_context.boot_id != self.configuration.boot_id
                or successful_context.boot_id != self.configuration.boot_id
                or handoff_context.producer_instance_id
                != self.producer_instance_id
                or successful_context.producer_instance_id
                != self.producer_instance_id
                or handoff_context.target_cgroup_path
                != str(self.configuration.target_cgroup)
                or successful_context.target_cgroup_path
                != str(self.configuration.target_cgroup)
                or successful_context.target_cgroup_id
                != self.configuration.target_cgroup_id
                or handoff_context.scope_match != "target_and_descendants"
                or successful_context.scope_match != "target_and_descendants"
                or handoff_context.watched_mounts
                != tuple(str(path) for path in self.configuration.watched_mounts)
                or handoff_context.trust_domain != self.configuration.trust_domain
                or handoff_context.mark_scope != self.configuration.mark_scope
                or not isinstance(handoff_terminal, TrustedExecutableHandoffTerminal)
                or handoff_terminal.status is not TrustedExecutableHandoffStatus.STOPPED
                or handoff_terminal.producer_instance_id
                != self.producer_instance_id
                or not isinstance(successful_terminal, TrustedSuccessfulExecTerminal)
                or successful_terminal.status is not TrustedSuccessfulExecStatus.STOPPED
                or successful_terminal.producer_instance_id
                != self.producer_instance_id
            ):
                raise TrustedExecutableAuthorityRuntimeError(
                    "executable authority terminal is not clean"
                )
            manifest = _canonical(
                {
                    "schema_version": TRUSTED_EXECUTABLE_AUTHORITY_CAPTURE_SCHEMA_V01,
                    "run_id": self.configuration.run_id,
                    "files": [
                        _binding(self.partial_directory / name)
                        for name in sorted(_EXPECTED_FILES)
                    ],
                }
            )
            _publish(self.partial_directory / "manifest.json", manifest)
            _rename(self.partial_directory, self.configuration.output_directory)
            return TrustedExecutableAuthorityRuntimeResult(
                output_directory=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                collector_exit_codes=exit_codes,
                manifest_sha256=hashlib.sha256(manifest).hexdigest(),
                handoff_observations=handoff_terminal.observations_written,
                successful_exec_observations=(
                    successful_terminal.observations_written
                ),
            )
        except Exception as exc:
            if self.partial_directory.exists():
                _retain_failure(
                    self.partial_directory,
                    self.configuration.output_directory,
                    self.configuration.run_id,
                    "authority-finalization-failed",
                    str(exc),
                )
            if isinstance(exc, TrustedExecutableAuthorityRuntimeError):
                raise
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority finalization failed"
            ) from exc

    def abort(self, reason: str) -> None:
        if self._finished:
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority session is already terminal"
            )
        self._finished = True
        try:
            self._stop()
        finally:
            _retain_failure(
                self.partial_directory,
                self.configuration.output_directory,
                self.configuration.run_id,
                "runtime-aborted",
                reason,
            )


def _watch_provenance(configuration: TrustedExecutableAuthorityRuntimeConfiguration) -> dict[str, str]:
    # Retained v0.1 provenance means mount scope only. Never reinterpret it as
    # filesystem coverage, and never publish filesystem mode under that schema.
    if configuration.mark_scope == 'filesystem':
        return {"schema_version": TRUSTED_EXECUTABLE_AUTHORITY_PROVENANCE_SCHEMA_V02,
                "mark_scope": configuration.mark_scope}
    return {"schema_version": TRUSTED_EXECUTABLE_AUTHORITY_PROVENANCE_SCHEMA_V01}


def activate_trusted_executable_authority_runtime(
    configuration: TrustedExecutableAuthorityRuntimeConfiguration,
    *,
    system: TrustedExecutableAuthoritySystem,
) -> TrustedExecutableAuthorityRuntimeSession:
    """Start both producers and return only after both readiness gates."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    try:
        parent = configuration.output_directory.parent.lstat()
    except OSError as exc:
        raise TrustedExecutableAuthorityRuntimeError(
            "executable authority output parent is unavailable"
        ) from exc
    if (
        not stat.S_ISDIR(parent.st_mode)
        or stat.S_IMODE(parent.st_mode) != 0o700
        or parent.st_uid != os.geteuid()
        or parent.st_nlink < 2
    ):
        raise TrustedExecutableAuthorityRuntimeError(
            "executable authority output parent is unsafe"
        )
    if system.cgroup_id(configuration.target_cgroup) != configuration.target_cgroup_id:
        raise TrustedExecutableAuthorityRuntimeError(
            "observed target cgroup identity disagrees"
        )
    for path in (
        configuration.handoff_collector,
        configuration.successful_exec_collector,
        configuration.successful_exec_bpf,
    ):
        _digest_file(path)
    partial = configuration.output_directory.parent / (
        f".{configuration.output_directory.name}.{uuid.uuid4().hex}.partial"
    )
    partial.mkdir(mode=0o700)
    producer = str(uuid.uuid4())
    request = TrustedExecutableAuthorityLaunchRequest(
        configuration=configuration,
        producer_instance_id=producer,
        handoff_partial=partial / "handoff.jsonl.partial",
        handoff_final=partial / "handoff.jsonl",
        handoff_stderr=partial / "handoff.stderr",
        successful_exec_partial_name="successful-exec.jsonl.partial",
        successful_exec_final_name="successful-exec.jsonl",
        successful_exec_stderr=partial / "successful-exec.stderr",
    )
    handle: TrustedExecutableAuthorityHandle | None = None
    try:
        _publish(
            partial / "runtime-provenance.json",
            _canonical(
                {
                    **_watch_provenance(configuration),
                    "run_id": configuration.run_id,
                    "producer_instance_id": producer,
                    "scope": {
                        "match": "target_and_descendants",
                        "target_cgroup_id": configuration.target_cgroup_id,
                        "target_cgroup_path": str(configuration.target_cgroup),
                    },
                    "watched_mounts": [str(path) for path in configuration.watched_mounts],
                    "trust_domain": configuration.trust_domain,
                    "inputs": [
                        {
                            "role": role,
                            "path": str(path),
                            "sha256": _digest_file(path),
                        }
                        for role, path in (
                            ("handoff-collector", configuration.handoff_collector),
                            (
                                "successful-exec-collector",
                                configuration.successful_exec_collector,
                            ),
                            ("successful-exec-bpf", configuration.successful_exec_bpf),
                        )
                    ],
                }
            ),
        )
        handle = system.start(request)
        system.wait_ready(handle, configuration.readiness_timeout_seconds)
        return TrustedExecutableAuthorityRuntimeSession(
            configuration, system, partial, handle, producer
        )
    except Exception as exc:
        try:
            if handle is not None:
                system.request_stop(handle)
                system.wait_stopped(handle, configuration.stop_timeout_seconds)
            _retain_failure(
                partial,
                configuration.output_directory,
                configuration.run_id,
                "authority-activation-failed",
                str(exc),
            )
        except Exception as cleanup:
            # A failed stop may leave a producer live. Preserve its unsealed
            # prefix rather than delete raw bytes or assert a sealed terminal.
            raise TrustedExecutableAuthorityRuntimeError(
                "executable authority activation cleanup failed; unsealed prefix retained"
            ) from cleanup
        if isinstance(exc, TrustedExecutableAuthorityRuntimeError):
            raise
        raise TrustedExecutableAuthorityRuntimeError(
            "executable authority activation failed"
        ) from exc


def verify_trusted_executable_authority_capture(
    configuration: TrustedExecutableAuthorityRuntimeConfiguration, *, expected_manifest_sha256: str,
) -> TrustedExecutableAuthorityRuntimeResult:
    """Independently replay one native pair against its original frozen inputs."""
    configuration.validate()
    root = configuration.output_directory
    if {item.name for item in root.iterdir()} != _EXPECTED_FILES | {"manifest.json"}:
        raise TrustedExecutableAuthorityRuntimeError("executable authority capture inventory disagrees")
    payload = _read_stable_file(root / "manifest.json")
    manifest = json.loads(payload)
    if (hashlib.sha256(payload).hexdigest() != expected_manifest_sha256 or payload != _canonical(manifest)
            or set(manifest) != {"schema_version", "run_id", "files"}
            or manifest["schema_version"] != TRUSTED_EXECUTABLE_AUTHORITY_CAPTURE_SCHEMA_V01
            or manifest["run_id"] != configuration.run_id
            or manifest["files"] != [_binding(root / name) for name in sorted(_EXPECTED_FILES)]):
        raise TrustedExecutableAuthorityRuntimeError("executable authority native manifest disagrees")
    handoff = decode_trusted_executable_handoff_stream(_read_stable_file(root / "handoff.jsonl"))
    success = decode_trusted_successful_exec_stream(_read_stable_file(root / "successful-exec.jsonl"))
    left, right, left_end, right_end = handoff[0], success[0], handoff[-1], success[-1]
    if (not isinstance(left, TrustedExecutableHandoffContext) or not isinstance(right, TrustedSuccessfulExecContext)
            or not isinstance(left_end, TrustedExecutableHandoffTerminal) or not isinstance(right_end, TrustedSuccessfulExecTerminal)
            or left_end.status is not TrustedExecutableHandoffStatus.STOPPED or right_end.status is not TrustedSuccessfulExecStatus.STOPPED
            or any(item.producer_instance_id != left.producer_instance_id for item in (right, left_end, right_end))
            or any(item.run_id != configuration.run_id or item.source_host != configuration.source_host
                   or item.boot_id != configuration.boot_id or item.target_cgroup_path != str(configuration.target_cgroup)
                   or item.scope_match != "target_and_descendants" for item in (left, right))
            or right.target_cgroup_id != configuration.target_cgroup_id
            or left.watched_mounts != tuple(str(path) for path in configuration.watched_mounts)
            or left.trust_domain != configuration.trust_domain
            or left.mark_scope != configuration.mark_scope):
        raise TrustedExecutableAuthorityRuntimeError("executable authority native contexts or terminals disagree")
    expected = {**_watch_provenance(configuration),
                "run_id": configuration.run_id, "producer_instance_id": left.producer_instance_id,
                "scope": {"match": "target_and_descendants", "target_cgroup_id": configuration.target_cgroup_id,
                          "target_cgroup_path": str(configuration.target_cgroup)},
                "watched_mounts": [str(path) for path in configuration.watched_mounts], "trust_domain": configuration.trust_domain,
                "inputs": [{"role": role, "path": str(path), "sha256": _digest_file(path)} for role, path in
                    (("handoff-collector", configuration.handoff_collector), ("successful-exec-collector", configuration.successful_exec_collector),
                     ("successful-exec-bpf", configuration.successful_exec_bpf))]}
    if _read_stable_file(root / "runtime-provenance.json") != _canonical(expected):
        raise TrustedExecutableAuthorityRuntimeError("executable authority native provenance disagrees")
    if _read_stable_file(root / "manifest.json") != payload:
        raise TrustedExecutableAuthorityRuntimeError("executable authority native capture changed during replay")
    return TrustedExecutableAuthorityRuntimeResult(root, configuration.run_id, (0, 0), expected_manifest_sha256,
                                                   left_end.observations_written, right_end.observations_written)
