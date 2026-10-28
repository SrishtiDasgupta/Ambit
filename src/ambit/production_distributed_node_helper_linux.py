"""Root-owned activation and finalization transaction for one allocation node."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

from .production_distributed_capture_linux import (
    ProductionDistributedNodeIdentity,
    observe_production_distributed_node_identity,
    observe_production_node_capture_ready,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_capture import (
    write_production_distributed_capture_record,
)


_MAX_EVIDENCE_BYTES = 64 * 1024 * 1024
_MAX_FAILURE_CAUSES = 8
_MAX_FAILURE_DETAIL_CHARACTERS = 512


class ProductionDistributedNodeHelperLinuxError(RuntimeError):
    """Raised after the helper has retained and cleaned an owned failure."""


@dataclass(frozen=True)
class ProductionDistributedNodeFinalization:
    """Exact sealed products returned by the existing channel composition."""

    evidence_manifest: Path
    sensor_bundle_outcome: Path
    qualified: bool
    failure_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.evidence_manifest, Path)
            or not self.evidence_manifest.is_absolute()
            or not isinstance(self.sensor_bundle_outcome, Path)
            or not self.sensor_bundle_outcome.is_absolute()
            or not isinstance(self.qualified, bool)
            or not isinstance(self.failure_codes, tuple)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
            or any(not isinstance(item, str) or not item for item in self.failure_codes)
            or self.qualified == bool(self.failure_codes)
        ):
            raise ProductionDistributedNodeHelperLinuxError(
                "node finalization result is invalid"
            )


class ProductionDistributedNodeRuntime(Protocol):
    """Adapter implemented by composition of the admitted channel runtimes."""

    @property
    def channel_preconditions(self) -> tuple[tuple[SensorChannel, Path], ...]: ...

    def abort(self, reason: str) -> None: ...

    def finalize(self) -> ProductionDistributedNodeFinalization: ...


@dataclass(frozen=True)
class ProductionDistributedNodeLiveCapture:
    """Owned live runtime after a write-once trusted registration."""

    identity: ProductionDistributedNodeIdentity
    ready: ProductionNodeCaptureReady
    runtime: ProductionDistributedNodeRuntime


def _stable_bytes(path: Path, label: str) -> bytes:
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
            or before.st_size > _MAX_EVIDENCE_BYTES
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedNodeHelperLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionDistributedNodeHelperLinuxError(f"{label} changed while read")
    return payload


def _write_private(path: Path, payload: bytes) -> None:
    if not path.is_absolute() or path == Path("/") or ".." in path.parts:
        raise ProductionDistributedNodeHelperLinuxError("evidence path is invalid")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _failure_detail(exc: Exception) -> str:
    parts = [" ".join(str(exc).split()) or type(exc).__name__]
    observed = {id(exc)}
    current = exc.__cause__
    while (
        isinstance(current, Exception)
        and id(current) not in observed
        and len(parts) < _MAX_FAILURE_CAUSES
    ):
        observed.add(id(current))
        detail = " ".join(str(current).split()) or type(current).__name__
        parts.append(f"caused by {type(current).__name__}: {detail}")
        current = current.__cause__
    return "; ".join(parts)[:_MAX_FAILURE_DETAIL_CHARACTERS]


def _failure_payload(
    *, stage: str, reason_code: str, exc: Exception, observed_at_utc: datetime
) -> bytes:
    document = {
        "schema_version": "ambit.production-distributed-node-failure/v0.1",
        "stage": stage,
        "reason_code": reason_code,
        "exception_type": type(exc).__name__,
        "detail": _failure_detail(exc),
        "observed_at_utc": observed_at_utc.isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z"),
    }
    return (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def retain_production_distributed_node_failure_evidence(
    *,
    destination: Path,
    stage: str,
    reason_code: str,
    exc: Exception,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> None:
    """Retain one private, write-once explanation of a node-side failure."""

    if (
        not isinstance(destination, Path)
        or not isinstance(stage, str)
        or not stage
        or not stage.isascii()
        or any(character.isspace() for character in stage)
        or not isinstance(reason_code, str)
        or not reason_code
        or not reason_code.isascii()
        or any(character.isspace() for character in reason_code)
        or not isinstance(exc, Exception)
        or not callable(clock)
    ):
        raise ProductionDistributedNodeHelperLinuxError(
            "node failure evidence inputs are invalid"
        )
    payload = _failure_payload(
        stage=stage,
        reason_code=reason_code,
        exc=exc,
        observed_at_utc=clock(),
    )
    _write_private(destination, payload)


def activate_production_distributed_node_capture(
    *,
    plan: ProductionDistributedCapturePlan,
    node_name: str,
    scheduler_job_id: int,
    job_cgroup_path: Path,
    activation_implementation: Path,
    registration_path: Path,
    failure_path: Path,
    failure_evidence_path: Path,
    activator: Callable[[], ProductionDistributedNodeRuntime],
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    effective_uid: int | None = None,
    observed_host_name: str | None = None,
) -> ProductionDistributedNodeLiveCapture:
    """Activate atomically, publish readiness, or retain one explicit failure.

    The activator must use the existing admitted channel runtimes and must itself
    unwind any partial prefix if it raises before returning the owned runtime.
    """

    if not callable(activator) or not callable(clock):
        raise ProductionDistributedNodeHelperLinuxError("activation inputs are invalid")
    identity = observe_production_distributed_node_identity(
        plan=plan,
        node_name=node_name,
        scheduler_job_id=scheduler_job_id,
        job_cgroup_path=job_cgroup_path,
        activation_implementation=activation_implementation,
        boot_id_path=boot_id_path,
        effective_uid=effective_uid,
        observed_host_name=observed_host_name,
    )
    runtime: ProductionDistributedNodeRuntime | None = None
    try:
        runtime = activator()
        preconditions = runtime.channel_preconditions
        if not callable(runtime.abort) or not callable(runtime.finalize):
            raise TypeError("runtime ownership interface is incomplete")
        ready = observe_production_node_capture_ready(
            plan=plan,
            node_name=node_name,
            scheduler_job_id=scheduler_job_id,
            job_cgroup_path=job_cgroup_path,
            activation_implementation=activation_implementation,
            channel_preconditions=preconditions,
            ready_at_utc=clock(),
            boot_id_path=boot_id_path,
            effective_uid=effective_uid,
            observed_host_name=observed_host_name,
        )
        write_production_distributed_capture_record(registration_path, ready)
        return ProductionDistributedNodeLiveCapture(identity, ready, runtime)
    except Exception as exc:
        cleanup_error: Exception | None = None
        if runtime is not None:
            try:
                runtime.abort("distributed-node-activation-failed")
            except Exception as cleanup_exc:
                cleanup_error = cleanup_exc
        observed = clock()
        payload = _failure_payload(
            stage="activation",
            reason_code="node-activation-failed",
            exc=exc,
            observed_at_utc=observed,
        )
        _write_private(failure_evidence_path, payload)
        failure = ProductionNodeCaptureFailure(
            run_id=plan.run_id,
            nonce=plan.nonce,
            cluster_name=plan.cluster_name,
            job_id=plan.job_id,
            node_name=node_name,
            boot_id=identity.boot_id,
            reason_code="node-activation-failed",
            evidence_sha256=hashlib.sha256(payload).hexdigest(),
            failed_at_utc=observed,
        )
        write_production_distributed_capture_record(failure_path, failure)
        detail = "distributed node activation failed"
        if cleanup_error is not None:
            detail += "; runtime cleanup failed"
        raise ProductionDistributedNodeHelperLinuxError(detail) from exc


def finalize_production_distributed_node_capture(
    *,
    live: ProductionDistributedNodeLiveCapture,
    terminal_path: Path,
    failure_evidence_path: Path,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> ProductionNodeCaptureTerminal:
    """Finalize once and retain a terminal record even when finalization fails."""

    if not isinstance(live, ProductionDistributedNodeLiveCapture) or not callable(clock):
        raise ProductionDistributedNodeHelperLinuxError("finalization inputs are invalid")
    try:
        result = live.runtime.finalize()
        if not isinstance(result, ProductionDistributedNodeFinalization):
            raise TypeError("runtime finalization result is invalid")
        manifest_sha256 = hashlib.sha256(
            _stable_bytes(result.evidence_manifest, "node evidence manifest")
        ).hexdigest()
        outcome_sha256 = hashlib.sha256(
            _stable_bytes(result.sensor_bundle_outcome, "sensor bundle outcome")
        ).hexdigest()
        qualified = result.qualified
        failure_codes = result.failure_codes
        observed = clock()
    except Exception as exc:
        try:
            live.runtime.abort("distributed-node-finalization-failed")
        except Exception:
            pass
        observed = clock()
        payload = _failure_payload(
            stage="finalization",
            reason_code="node-finalization-failed",
            exc=exc,
            observed_at_utc=observed,
        )
        _write_private(failure_evidence_path, payload)
        manifest_sha256 = hashlib.sha256(payload).hexdigest()
        outcome_sha256 = manifest_sha256
        qualified = False
        failure_codes = ("node-finalization-failed",)
    terminal = ProductionNodeCaptureTerminal(
        run_id=live.ready.run_id,
        job_id=live.ready.job_id,
        node_name=live.ready.node_name,
        boot_id=live.ready.boot_id,
        evidence_manifest_sha256=manifest_sha256,
        sensor_bundle_outcome_sha256=outcome_sha256,
        qualified=qualified,
        failure_codes=failure_codes,
        finished_at_utc=observed,
    )
    write_production_distributed_capture_record(terminal_path, terminal)
    return terminal
