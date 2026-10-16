"""Shell-free Linux launcher for one production Apptainer gate lifetime."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Mapping, Protocol

from .production_apptainer_precondition import (
    ProductionApptainerPreconditionActivation,
)


PRODUCTION_APPTAINER_LAUNCH_SCHEMA_V01 = (
    "ambit.production-apptainer-launch/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_EXTERNAL_BYTES = 128 * 1024 * 1024 * 1024
_MAX_PROC_BYTES = 1024 * 1024


class ProductionApptainerLauncherLinuxError(RuntimeError):
    """Raised when the trusted launcher cannot bind one exact child lifetime."""


class ProductionLaunchedProcess(Protocol):
    """The owned subset of the subprocess interface used by the lifecycle."""

    pid: int

    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...

    def kill(self) -> None: ...


def _absolute(value: object, field: str) -> Path:
    path = Path(value) if isinstance(value, (str, Path)) else None
    if (
        path is None
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or str(path) != str(value)
    ):
        raise ProductionApptainerLauncherLinuxError(f"{field} is invalid")
    return path


def _relative(value: object, field: str) -> str:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionApptainerLauncherLinuxError(f"{field} is invalid")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionApptainerLauncherLinuxError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class ProductionApptainerLaunchRequest:
    """Frozen inputs for spawning the measured command behind its gate."""

    coordination_root: Path
    barrier_root: Path
    run_id: str
    nonce: str
    cluster_name: str
    apptainer_path: Path
    apptainer_sha256: str
    sif_path: Path
    sif_sha256: str
    gate_path: Path
    gate_sha256: str
    execution_uid: int
    execution_gid: int
    command_argv: tuple[str, ...]
    runtime_options: tuple[str, ...]
    live_relative_path: str
    configuration_relative_path: str
    implementation_manifest_relative_path: str

    def __post_init__(self) -> None:
        _absolute(self.coordination_root, "coordination root")
        _absolute(self.barrier_root, "barrier root")
        if (
            self.barrier_root.parts[: len(self.coordination_root.parts)]
            == self.coordination_root.parts
            or self.coordination_root.parts[: len(self.barrier_root.parts)]
            == self.barrier_root.parts
        ):
            raise ProductionApptainerLauncherLinuxError(
                "barrier root must not overlap trusted evidence"
            )
        _absolute(self.apptainer_path, "Apptainer path")
        _absolute(self.sif_path, "SIF path")
        _absolute(self.gate_path, "production gate path")
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionApptainerLauncherLinuxError("run_id is invalid")
        _digest(self.nonce, "nonce")
        _digest(self.apptainer_sha256, "Apptainer digest")
        _digest(self.sif_sha256, "SIF digest")
        _digest(self.gate_sha256, "production gate digest")
        if (
            isinstance(self.execution_uid, bool)
            or not isinstance(self.execution_uid, int)
            or self.execution_uid < 1
            or isinstance(self.execution_gid, bool)
            or not isinstance(self.execution_gid, int)
            or self.execution_gid < 1
        ):
            raise ProductionApptainerLauncherLinuxError(
                "execution identity is invalid"
            )
        if (
            not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not self.cluster_name.isascii()
            or any(character.isspace() for character in self.cluster_name)
        ):
            raise ProductionApptainerLauncherLinuxError(
                "cluster_name is invalid"
            )
        if (
            not isinstance(self.command_argv, tuple)
            or not self.command_argv
            or any(
                not isinstance(item, str) or not item or "\0" in item
                for item in self.command_argv
            )
            or not PurePosixPath(self.command_argv[0]).is_absolute()
        ):
            raise ProductionApptainerLauncherLinuxError(
                "command argv is invalid"
            )
        if (
            not isinstance(self.runtime_options, tuple)
            or any(
                not isinstance(item, str)
                or not item
                or "\0" in item
                or item == "--"
                for item in self.runtime_options
            )
        ):
            raise ProductionApptainerLauncherLinuxError(
                "runtime options are invalid"
            )
        _relative(self.live_relative_path, "live relative path")
        _relative(
            self.configuration_relative_path,
            "configuration relative path",
        )
        _relative(
            self.implementation_manifest_relative_path,
            "implementation manifest relative path",
        )


@dataclass(frozen=True)
class ProductionApptainerLaunch:
    """An owned live child plus immutable facts needed by its verifier."""

    process: ProductionLaunchedProcess
    activation: ProductionApptainerPreconditionActivation
    barrier_root: Path
    launch_record_path: Path
    stdout_path: Path
    stderr_path: Path


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _private_root(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionApptainerLauncherLinuxError(
            "coordination root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionApptainerLauncherLinuxError(
            "coordination root must be a private real directory"
        )


def _private_barrier(
    path: Path,
    *,
    execution_uid: int,
    execution_gid: int,
) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionApptainerLauncherLinuxError(
            "barrier root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != execution_uid
        or metadata.st_gid != execution_gid
    ):
        raise ProductionApptainerLauncherLinuxError(
            "barrier root must belong exclusively to the execution identity"
        )


def _stable_sha256(path: Path, label: str, *, executable: bool) -> str:
    digest = hashlib.sha256()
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
            or before.st_size > _MAX_EXTERNAL_BYTES
            or (executable and before.st_mode & 0o111 == 0)
        ):
            raise OSError("unsafe")
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionApptainerLauncherLinuxError(
            f"{label} must be a stable regular file"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ProductionApptainerLauncherLinuxError(
            f"{label} changed while hashed"
        )
    return digest.hexdigest()


def observe_process_start_ticks(
    pid: int,
    *,
    proc_root: Path = Path("/proc"),
) -> int:
    """Read one process start identity twice from procfs."""

    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        raise ProductionApptainerLauncherLinuxError("launcher PID is invalid")

    def read() -> int:
        path = Path(proc_root) / str(pid) / "stat"
        try:
            payload = path.read_bytes()
            if not payload or len(payload) > _MAX_PROC_BYTES:
                raise OSError("unsafe")
            text = payload.decode("ascii").strip()
            opening = text.index("(")
            closing = text.rindex(")")
            if int(text[:opening].strip()) != pid:
                raise ValueError("pid")
            fields = text[closing + 1 :].strip().split()
            value = int(fields[19])
        except (OSError, IndexError, UnicodeDecodeError, ValueError) as exc:
            raise ProductionApptainerLauncherLinuxError(
                "launcher process identity is unavailable"
            ) from exc
        if value < 1:
            raise ProductionApptainerLauncherLinuxError(
                "launcher process identity is invalid"
            )
        return value

    first = read()
    if read() != first:
        raise ProductionApptainerLauncherLinuxError(
            "launcher process lifetime changed during observation"
        )
    return first


def _open_output(path: Path) -> int:
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        os.fchmod(descriptor, 0o600)
        return descriptor
    except OSError as exc:
        raise ProductionApptainerLauncherLinuxError(
            "launcher output path is unavailable"
        ) from exc


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    except OSError as exc:
        raise ProductionApptainerLauncherLinuxError(
            "launch record cannot be written exactly once"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _stop_owned(process: ProductionLaunchedProcess) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5.0)


def terminate_production_apptainer_launch(
    launch: ProductionApptainerLaunch,
) -> None:
    """Terminate only the launcher-owned child, idempotently."""

    if not isinstance(launch, ProductionApptainerLaunch):
        raise ProductionApptainerLauncherLinuxError(
            "owned Apptainer launch is invalid"
        )
    try:
        _stop_owned(launch.process)
    except BaseException as exc:
        raise ProductionApptainerLauncherLinuxError(
            "owned Apptainer process could not be terminated"
        ) from exc


def _launch_argv(request: ProductionApptainerLaunchRequest) -> tuple[str, ...]:
    return (
        str(request.apptainer_path),
        "exec",
        *request.runtime_options,
        str(request.sif_path),
        str(request.gate_path),
        "--coordination-root",
        str(request.barrier_root),
        "--run-id",
        request.run_id,
        "--nonce",
        request.nonce,
        "--cluster-name",
        request.cluster_name,
        "--sif-path",
        str(request.sif_path),
        "--sif-sha256",
        request.sif_sha256,
        "--",
        *request.command_argv,
    )


PopenFactory = Callable[..., ProductionLaunchedProcess]
ProcessStartObserver = Callable[[int], int]


def _minimal_environment(source: Mapping[str, str]) -> dict[str, str]:
    result = {"PATH": "/usr/bin:/bin", "LANG": "C"}
    for name in ("SLURM_JOB_ID", "SLURM_STEP_ID"):
        value = source.get(name)
        if isinstance(value, str) and value and "\0" not in value:
            result[name] = value
    return result


def launch_production_apptainer_gate(
    request: ProductionApptainerLaunchRequest,
    *,
    popen: PopenFactory = subprocess.Popen,
    process_start_observer: ProcessStartObserver = observe_process_start_ticks,
    environment: Mapping[str, str] | None = None,
) -> ProductionApptainerLaunch:
    """Spawn one exact gate and retain its strong launcher identity."""

    if not isinstance(request, ProductionApptainerLaunchRequest):
        raise ProductionApptainerLauncherLinuxError("launch request is invalid")
    if not callable(popen) or not callable(process_start_observer):
        raise ProductionApptainerLauncherLinuxError("launcher dependency is invalid")
    if environment is not None and (
        not isinstance(environment, Mapping)
        or any(
            not isinstance(key, str)
            or not key
            or "=" in key
            or "\0" in key
            or not isinstance(value, str)
            or "\0" in value
            for key, value in environment.items()
        )
    ):
        raise ProductionApptainerLauncherLinuxError(
            "launcher environment is invalid"
        )
    _private_root(request.coordination_root)
    _private_barrier(
        request.barrier_root,
        execution_uid=request.execution_uid,
        execution_gid=request.execution_gid,
    )
    apptainer_before = _stable_sha256(
        request.apptainer_path, "Apptainer executable", executable=True
    )
    sif_before = _stable_sha256(request.sif_path, "SIF", executable=False)
    gate_before = _stable_sha256(
        request.gate_path, "production gate", executable=True
    )
    if apptainer_before != request.apptainer_sha256:
        raise ProductionApptainerLauncherLinuxError(
            "Apptainer executable digest disagrees"
        )
    if sif_before != request.sif_sha256:
        raise ProductionApptainerLauncherLinuxError("SIF digest disagrees")
    if gate_before != request.gate_sha256:
        raise ProductionApptainerLauncherLinuxError(
            "production gate digest disagrees"
        )

    stdout_path = request.coordination_root / "apptainer-launch.stdout"
    stderr_path = request.coordination_root / "apptainer-launch.stderr"
    record_path = request.coordination_root / "apptainer-launch.json"
    if record_path.exists():
        raise ProductionApptainerLauncherLinuxError(
            "launch record already exists"
        )
    stdout_descriptor = _open_output(stdout_path)
    try:
        stderr_descriptor = _open_output(stderr_path)
    except Exception:
        os.close(stdout_descriptor)
        raise
    argv = _launch_argv(request)
    process: ProductionLaunchedProcess | None = None
    try:
        process = popen(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=stdout_descriptor,
            stderr=stderr_descriptor,
            shell=False,
            close_fds=True,
            cwd=str(request.barrier_root),
            env=(
                _minimal_environment(os.environ)
                if environment is None
                else dict(environment)
            ),
            user=request.execution_uid,
            group=request.execution_gid,
        )
    except Exception as exc:
        raise ProductionApptainerLauncherLinuxError(
            "Apptainer process could not be started"
        ) from exc
    finally:
        os.close(stdout_descriptor)
        os.close(stderr_descriptor)

    try:
        if (
            isinstance(process.pid, bool)
            or not isinstance(process.pid, int)
            or process.pid < 1
            or process.poll() is not None
        ):
            raise ProductionApptainerLauncherLinuxError(
                "Apptainer process exited before identity capture"
            )
        try:
            process_start_ticks = process_start_observer(process.pid)
        except ProductionApptainerLauncherLinuxError:
            raise
        except Exception as exc:
            raise ProductionApptainerLauncherLinuxError(
                "launcher process identity capture failed"
            ) from exc
        if (
            isinstance(process_start_ticks, bool)
            or not isinstance(process_start_ticks, int)
            or process_start_ticks < 1
            or process.poll() is not None
        ):
            raise ProductionApptainerLauncherLinuxError(
                "Apptainer process exited before identity capture"
            )
        if _stable_sha256(
            request.apptainer_path,
            "Apptainer executable",
            executable=True,
        ) != apptainer_before:
            raise ProductionApptainerLauncherLinuxError(
                "Apptainer executable changed during launch"
            )
        if _stable_sha256(request.sif_path, "SIF", executable=False) != sif_before:
            raise ProductionApptainerLauncherLinuxError(
                "SIF changed during launch"
            )
        if (
            _stable_sha256(
                request.gate_path, "production gate", executable=True
            )
            != gate_before
        ):
            raise ProductionApptainerLauncherLinuxError(
                "production gate changed during launch"
            )
        activation = ProductionApptainerPreconditionActivation(
            live_relative_path=request.live_relative_path,
            configuration_relative_path=request.configuration_relative_path,
            implementation_manifest_relative_path=(
                request.implementation_manifest_relative_path
            ),
            apptainer_path=request.apptainer_path,
            apptainer_sha256=request.apptainer_sha256,
            sif_path=request.sif_path,
            sif_sha256=request.sif_sha256,
            barrier_root=request.barrier_root,
            gate_path=request.gate_path,
            gate_sha256=request.gate_sha256,
            launcher_pid=process.pid,
            launcher_process_start_ticks=process_start_ticks,
            launch_argv=argv,
            runtime_options=request.runtime_options,
        )
        _write_once(
            record_path,
            _canonical(
                {
                    "schema_version": PRODUCTION_APPTAINER_LAUNCH_SCHEMA_V01,
                    "run_id": request.run_id,
                    "launcher_pid": process.pid,
                    "launcher_process_start_ticks": process_start_ticks,
                    "apptainer_path": str(request.apptainer_path),
                    "apptainer_sha256": request.apptainer_sha256,
                    "sif_path": str(request.sif_path),
                    "sif_sha256": request.sif_sha256,
                    "gate_path": str(request.gate_path),
                    "gate_sha256": request.gate_sha256,
                    "runtime_options": list(request.runtime_options),
                    "launch_argv": list(argv),
                }
            ),
        )
        return ProductionApptainerLaunch(
            process=process,
            activation=activation,
            barrier_root=request.barrier_root,
            launch_record_path=record_path,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
    except Exception:
        _stop_owned(process)
        raise
