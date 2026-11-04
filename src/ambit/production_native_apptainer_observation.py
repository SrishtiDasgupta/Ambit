"""Root-observed Apptainer invocation identity for scheduler-native tasks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


SCHEMA = "ambit.production-native-apptainer-invocation/v0.1"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]{0,127}$")
_MAX_FILE_BYTES = 1024 * 1024 * 1024
_MAX_ARGUMENTS = 256
_MAX_ARGUMENT_BYTES = 64 * 1024
_DIGEST_FLIGHTS_LOCK = threading.Lock()
_DIGEST_FLIGHTS: dict[tuple[object, ...], "_DigestFlight"] = {}


class ProductionNativeApptainerObservationError(RuntimeError):
    """Raised when Slurm's observed command cannot prove the frozen invocation."""


@dataclass
class _DigestFlight:
    event: threading.Event
    digest: str | None = None
    error: BaseException | None = None


def _canonical_argv(argv: tuple[str, ...]) -> bytes:
    return (
        json.dumps(list(argv), ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _file_identity(path: Path, value: os.stat_result) -> tuple[object, ...]:
    return (
        str(path),
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_gid,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def _safe_file_metadata(path: Path) -> os.stat_result:
    metadata = path.lstat()
    if (
        not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or metadata.st_size < 1
        or metadata.st_size > _MAX_FILE_BYTES
        or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    ):
        raise OSError("unsafe")
    return metadata


def _sha256_file_uncached(
    path: Path, field: str, metadata: os.stat_result
) -> str:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        digest = hashlib.sha256()
        size = 0
        while chunk := os.read(descriptor, 1024 * 1024):
            size += len(chunk)
            digest.update(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeApptainerObservationError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if (
        _file_identity(path, metadata) != _file_identity(path, before)
        or _file_identity(path, before) != _file_identity(path, after)
    ):
        raise ProductionNativeApptainerObservationError(
            f"{field} changed while observed"
        )
    if size != before.st_size:
        raise ProductionNativeApptainerObservationError(
            f"{field} changed while observed"
        )
    return digest.hexdigest()


def _sha256_file(path: Path, field: str) -> str:
    """Coalesce only concurrent hashes of one exact filesystem identity.

    The persistent node service receives concurrent callbacks for ranks that use
    the same Apptainer executable and image.  One in-flight hash serves callbacks
    that overlap it, but the result is removed immediately on completion so a later
    step always performs a new stable full-file observation.
    """

    try:
        metadata = _safe_file_metadata(path)
    except OSError as exc:
        raise ProductionNativeApptainerObservationError(
            f"{field} is unavailable or unsafe"
        ) from exc
    key = _file_identity(path, metadata)
    with _DIGEST_FLIGHTS_LOCK:
        flight = _DIGEST_FLIGHTS.get(key)
        owner = flight is None
        if flight is None:
            flight = _DigestFlight(event=threading.Event())
            _DIGEST_FLIGHTS[key] = flight
    if owner:
        try:
            flight.digest = _sha256_file_uncached(path, field, metadata)
        except BaseException as exc:
            flight.error = exc
        finally:
            flight.event.set()
            with _DIGEST_FLIGHTS_LOCK:
                if _DIGEST_FLIGHTS.get(key) is flight:
                    del _DIGEST_FLIGHTS[key]
    else:
        flight.event.wait()
        try:
            current = _safe_file_metadata(path)
        except OSError as exc:
            raise ProductionNativeApptainerObservationError(
                f"{field} is unavailable or unsafe"
            ) from exc
        if _file_identity(path, current) != key:
            raise ProductionNativeApptainerObservationError(
                f"{field} changed while observed"
            )
    if flight.error is not None:
        raise flight.error
    if flight.digest is None:
        raise ProductionNativeApptainerObservationError(
            f"{field} observation did not produce a digest"
        )
    return flight.digest


def _absolute(value: str, field: str) -> Path:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or not path.is_absolute()
        or path == PurePosixPath("/")
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionNativeApptainerObservationError(f"{field} is invalid")
    return Path(value)


def _parse_job_argv(
    argv: tuple[str, ...],
) -> tuple[Path, Path, tuple[str, ...]]:
    if (
        not isinstance(argv, tuple)
        or not 5 <= len(argv) <= _MAX_ARGUMENTS
        or any(
            not isinstance(item, str)
            or not item
            or "\x00" in item
            for item in argv
        )
        or sum(len(item.encode("utf-8")) + 1 for item in argv)
        > _MAX_ARGUMENT_BYTES
    ):
        raise ProductionNativeApptainerObservationError("job argv is invalid")
    apptainer = _absolute(argv[0], "Apptainer executable")
    if argv[1] != "exec":
        raise ProductionNativeApptainerObservationError(
            "job argv is not an Apptainer exec"
        )
    index = 2
    bind_count = 0
    working_directory_count = 0
    while index < len(argv) and argv[index].startswith("--"):
        option = argv[index]
        if option not in {"--bind", "--pwd"} or index + 1 >= len(argv):
            raise ProductionNativeApptainerObservationError(
                "Apptainer option set is unsupported"
            )
        value = argv[index + 1]
        if option == "--bind":
            bind_count += 1
        else:
            working_directory_count += 1
            if not PurePosixPath(value).is_absolute():
                raise ProductionNativeApptainerObservationError(
                    "Apptainer working directory is invalid"
                )
        index += 2
    if bind_count < 1 or working_directory_count != 1 or index + 1 >= len(argv):
        raise ProductionNativeApptainerObservationError(
            "Apptainer invocation shape is incomplete"
        )
    image = _absolute(argv[index], "workload image")
    workload = argv[index + 1 :]
    _absolute(workload[0], "workload executable")
    return apptainer, image, workload


@dataclass(frozen=True)
class ProductionNativeApptainerInvocation:
    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    node_name: str
    global_task_id: int
    local_task_id: int
    task_pid: int
    job_argv: tuple[str, ...]
    job_argv_sha256: str
    apptainer_path: str
    apptainer_sha256: str
    image_path: str
    image_sha256: str
    workload_argv: tuple[str, ...]
    workload_argv_sha256: str
    observed_at_utc: datetime
    verification: str = "pass"
    schema_version: str = SCHEMA

    def __post_init__(self) -> None:
        if (
            self.schema_version != SCHEMA
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not isinstance(self.node_name, str)
            or not self.node_name
            or self.verification != "pass"
        ):
            raise ProductionNativeApptainerObservationError(
                "invocation identity is invalid"
            )
        for field in ("job_id", "task_pid"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ProductionNativeApptainerObservationError(
                    f"{field} is invalid"
                )
        for field in ("step_number", "global_task_id", "local_task_id"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ProductionNativeApptainerObservationError(
                    f"{field} is invalid"
                )
        for field in (
            "job_argv_sha256",
            "apptainer_sha256",
            "image_sha256",
            "workload_argv_sha256",
        ):
            if _DIGEST.fullmatch(getattr(self, field)) is None:
                raise ProductionNativeApptainerObservationError(
                    f"{field} is invalid"
                )
        apptainer, image, workload = _parse_job_argv(self.job_argv)
        if (
            self.apptainer_path != str(apptainer)
            or self.image_path != str(image)
            or self.workload_argv != workload
            or self.job_argv_sha256
            != hashlib.sha256(_canonical_argv(self.job_argv)).hexdigest()
            or self.workload_argv_sha256
            != hashlib.sha256(_canonical_argv(self.workload_argv)).hexdigest()
            or not isinstance(self.observed_at_utc, datetime)
            or self.observed_at_utc.tzinfo is None
            or self.observed_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.observed_at_utc)
        ):
            raise ProductionNativeApptainerObservationError(
                "invocation observation disagrees"
            )


def encode_production_native_apptainer_invocation(
    value: ProductionNativeApptainerInvocation,
) -> bytes:
    if not isinstance(value, ProductionNativeApptainerInvocation):
        raise ProductionNativeApptainerObservationError(
            "invocation observation is invalid"
        )
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_number": value.step_number,
        "node_name": value.node_name,
        "global_task_id": value.global_task_id,
        "local_task_id": value.local_task_id,
        "task_pid": value.task_pid,
        "job_argv": list(value.job_argv),
        "job_argv_sha256": value.job_argv_sha256,
        "apptainer_path": value.apptainer_path,
        "apptainer_sha256": value.apptainer_sha256,
        "image_path": value.image_path,
        "image_sha256": value.image_sha256,
        "workload_argv": list(value.workload_argv),
        "workload_argv_sha256": value.workload_argv_sha256,
        "observed_at_utc": value.observed_at_utc.isoformat().replace(
            "+00:00", "Z"
        ),
        "verification": value.verification,
    }
    return (
        json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def decode_production_native_apptainer_invocation(
    payload: bytes,
) -> ProductionNativeApptainerInvocation:
    try:
        document = json.loads(payload)
        value = ProductionNativeApptainerInvocation(
            run_id=document["run_id"],
            cluster_name=document["cluster_name"],
            job_id=document["job_id"],
            step_number=document["step_number"],
            node_name=document["node_name"],
            global_task_id=document["global_task_id"],
            local_task_id=document["local_task_id"],
            task_pid=document["task_pid"],
            job_argv=tuple(document["job_argv"]),
            job_argv_sha256=document["job_argv_sha256"],
            apptainer_path=document["apptainer_path"],
            apptainer_sha256=document["apptainer_sha256"],
            image_path=document["image_path"],
            image_sha256=document["image_sha256"],
            workload_argv=tuple(document["workload_argv"]),
            workload_argv_sha256=document["workload_argv_sha256"],
            observed_at_utc=datetime.fromisoformat(
                document["observed_at_utc"].removesuffix("Z") + "+00:00"
            ),
            verification=document["verification"],
            schema_version=document["schema_version"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeApptainerObservationError(
            "invocation observation is invalid"
        ) from exc
    if encode_production_native_apptainer_invocation(value) != payload:
        raise ProductionNativeApptainerObservationError(
            "invocation observation is noncanonical"
        )
    return value


def write_production_native_apptainer_invocation(
    path: Path, value: ProductionNativeApptainerInvocation
) -> None:
    payload = encode_production_native_apptainer_invocation(value)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def observe_production_native_apptainer_invocation(
    *,
    run_id: str,
    cluster_name: str,
    job_id: int,
    step_number: int,
    node_name: str,
    global_task_id: int,
    local_task_id: int,
    task_pid: int,
    job_argv: tuple[str, ...],
    expected_image_sha256: str,
    expected_workload_argv_sha256: str | None = None,
    expected_workload_argv_sha256s: tuple[str, ...] | None = None,
    expected_apptainer_sha256: str | None = None,
    expected_apptainer_sha256s: tuple[str, ...] | None = None,
    observed_at_utc: datetime | None = None,
) -> ProductionNativeApptainerInvocation:
    """Observe files and argv supplied by Slurm, then require frozen identities."""

    approved_apptainer_sha256s = (
        expected_apptainer_sha256s
        if expected_apptainer_sha256s is not None
        else (expected_apptainer_sha256,)
    )
    approved_workload_argv_sha256s = (
        expected_workload_argv_sha256s
        if expected_workload_argv_sha256s is not None
        else (expected_workload_argv_sha256,)
    )
    if (
        not isinstance(approved_apptainer_sha256s, tuple)
        or not approved_apptainer_sha256s
        or approved_apptainer_sha256s
        != tuple(sorted(set(approved_apptainer_sha256s)))
        or any(
            not isinstance(value, str) or _DIGEST.fullmatch(value) is None
            for value in approved_apptainer_sha256s
        )
    ):
        raise ProductionNativeApptainerObservationError(
            "expected Apptainer digest set is invalid"
        )
    if (
        not isinstance(approved_workload_argv_sha256s, tuple)
        or not approved_workload_argv_sha256s
        or approved_workload_argv_sha256s
        != tuple(sorted(set(approved_workload_argv_sha256s)))
        or any(
            not isinstance(value, str) or _DIGEST.fullmatch(value) is None
            for value in approved_workload_argv_sha256s
        )
    ):
        raise ProductionNativeApptainerObservationError(
            "expected workload argv digest set is invalid"
        )
    if (
        not isinstance(expected_image_sha256, str)
        or _DIGEST.fullmatch(expected_image_sha256) is None
    ):
        raise ProductionNativeApptainerObservationError(
            "expected image digest is invalid"
        )
    apptainer, image, workload = _parse_job_argv(job_argv)
    apptainer_sha256 = _sha256_file(apptainer, "Apptainer executable")
    image_sha256 = _sha256_file(image, "workload image")
    workload_sha256 = hashlib.sha256(_canonical_argv(workload)).hexdigest()
    if (
        apptainer_sha256 not in approved_apptainer_sha256s
        or image_sha256 != expected_image_sha256
        or workload_sha256 not in approved_workload_argv_sha256s
    ):
        raise ProductionNativeApptainerObservationError(
            "observed invocation disagrees with frozen identity"
        )
    return ProductionNativeApptainerInvocation(
        run_id=run_id,
        cluster_name=cluster_name,
        job_id=job_id,
        step_number=step_number,
        node_name=node_name,
        global_task_id=global_task_id,
        local_task_id=local_task_id,
        task_pid=task_pid,
        job_argv=job_argv,
        job_argv_sha256=hashlib.sha256(_canonical_argv(job_argv)).hexdigest(),
        apptainer_path=str(apptainer),
        apptainer_sha256=apptainer_sha256,
        image_path=str(image),
        image_sha256=image_sha256,
        workload_argv=workload,
        workload_argv_sha256=workload_sha256,
        observed_at_utc=observed_at_utc or datetime.now(timezone.utc),
    )
