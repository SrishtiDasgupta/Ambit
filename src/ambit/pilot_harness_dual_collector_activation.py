"""Atomic pilot activation boundary for process and filesystem collectors."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from .pilot_filesystem_channel_plan import PilotFilesystemChannelPlan
from .pilot_harness_collector_activation import (
    Handle,
    PilotHarnessCollectorActivationError,
    PilotHarnessCollectorActivationOperations,
    PilotHarnessCollectorConfiguration,
    PilotHarnessCollectorSession,
    _require_previous,
    _transition,
    evaluate_pilot_harness_collector_active,
)
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_job_release import (
    build_pilot_harness_dual_sensor_job_release,
    publish_pilot_harness_job_release_as_uid,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .storage.pilot_harness_journal_store import append_pilot_harness_transition


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessDualCollectorActivationError(RuntimeError):
    """Raised unless both admitted collectors are active before job release."""


class PilotFilesystemActivationOperations(Protocol):
    def start(
        self,
        deployment,
        channel,
        ready,
        *,
        readiness_timeout_seconds: int,
        stop_timeout_seconds: int,
    ): ...
    def capture(self, deployment, channel, ready, handle): ...
    def seal(self, deployment, channel, ready, capture) -> str: ...
    def ensure_alive(self, handle) -> None: ...
    def stop(self, handle) -> None: ...


@dataclass(frozen=True)
class PilotHarnessDualCollectorSession(PilotHarnessCollectorSession[Handle]):
    filesystem_handle: object
    filesystem_active_capture: object
    filesystem_context_sha256: str


def _stop_quietly(operations: object, handle: object | None) -> None:
    if handle is None:
        return
    try:
        operations.stop(handle)  # type: ignore[attr-defined]
    except Exception:
        pass


def activate_pilot_harness_dual_collectors_and_release_job(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    previous: PilotHarnessTransition,
    process_configuration: PilotHarnessCollectorConfiguration,
    filesystem_plan: PilotFilesystemChannelPlan,
    *,
    process_operations: PilotHarnessCollectorActivationOperations[Handle],
    filesystem_operations: PilotFilesystemActivationOperations,
    release_publisher: Callable[[Path, PilotBarrierRecord, int], Path]
    = publish_pilot_harness_job_release_as_uid,
) -> PilotHarnessDualCollectorSession:
    """Prove both streams active, then publish one exact v0.2 job release."""

    _require_previous(plan, ready, previous)
    process_handle = None
    filesystem_handle = None
    current = previous
    try:
        process_handle = process_operations.start(
            plan, ready, process_configuration
        )
        filesystem_handle = filesystem_operations.start(
            plan,
            filesystem_plan,
            ready,
            readiness_timeout_seconds=(
                process_configuration.readiness_timeout_seconds
            ),
            stop_timeout_seconds=process_configuration.stop_timeout_seconds,
        )
        process_operations.wait_ready(
            process_handle,
            process_configuration.readiness_timeout_seconds,
        )
        process_capture = evaluate_pilot_harness_collector_active(
            plan,
            ready,
            process_configuration,
            process_operations.capture(
                plan, ready, process_configuration, process_handle
            ),
        )
        process_digest = process_operations.seal(
            plan, ready, process_capture
        )
        filesystem_capture = filesystem_operations.capture(
            plan, filesystem_plan, ready, filesystem_handle
        )
        filesystem_digest = filesystem_operations.seal(
            plan, filesystem_plan, ready, filesystem_capture
        )
        if (
            not isinstance(process_digest, str)
            or not _SHA256_RE.fullmatch(process_digest)
            or not isinstance(filesystem_digest, str)
            or not _SHA256_RE.fullmatch(filesystem_digest)
        ):
            raise PilotHarnessDualCollectorActivationError(
                "a durable collector context digest is invalid"
            )
        process_operations.ensure_alive(process_handle)
        filesystem_operations.ensure_alive(filesystem_handle)
        active = _transition(
            current,
            PilotHarnessPhase.COLLECTOR_ACTIVE,
            process_operations.clock(),
            collector_context_sha256=process_digest,
        )
        append_pilot_harness_transition(plan.evidence_root / "journal", active)
        current = active
        release = build_pilot_harness_dual_sensor_job_release(
            plan,
            ready,
            active,
            process_sensor_instance_id=(
                process_capture.context_record.sensor_instance_id
            ),
            process_context_sha256=process_digest,
            filesystem_sensor_instance_id=(
                filesystem_capture.context_record.sensor_instance_id
            ),
            filesystem_context_sha256=filesystem_digest,
            created_at_utc=process_operations.clock(),
        )
        release_publisher(
            plan.coordination_root,
            release,
            plan.expected_submitter_uid,
        )
        if (
            release.record_type is not BarrierRecordType.JOB_RELEASE
            or tuple(item.channel for item in release.sensor_bindings)
            != ("filesystem", "process-lifecycle")
            or release.sensor_bindings[0].durable_context_sha256
            != filesystem_digest
            or release.sensor_bindings[1].durable_context_sha256
            != process_digest
        ):
            raise PilotHarnessDualCollectorActivationError(
                "published dual-sensor release is inconsistent"
            )
        released = _transition(
            current,
            PilotHarnessPhase.JOB_RELEASED,
            process_operations.clock(),
            collector_context_sha256=process_digest,
            publication_fs_uid=plan.expected_submitter_uid,
        )
        append_pilot_harness_transition(plan.evidence_root / "journal", released)
        return PilotHarnessDualCollectorSession(
            process_handle,
            process_capture,
            release,
            process_digest,
            released,
            filesystem_handle,
            filesystem_capture,
            filesystem_digest,
        )
    except Exception as exc:
        _stop_quietly(filesystem_operations, filesystem_handle)
        _stop_quietly(process_operations, process_handle)
        try:
            append_pilot_harness_transition(
                plan.evidence_root / "journal",
                _transition(
                    current,
                    PilotHarnessPhase.FAILED,
                    process_operations.clock(),
                    collector_context_sha256=current.collector_context_sha256,
                    failure_code="dual-collector-activation-or-release-failed",
                ),
            )
        except Exception:
            pass
        if isinstance(exc, PilotHarnessDualCollectorActivationError):
            raise
        if isinstance(exc, PilotHarnessCollectorActivationError):
            raise PilotHarnessDualCollectorActivationError(str(exc)) from exc
        raise PilotHarnessDualCollectorActivationError(
            "dual collector activation or job release failed"
        ) from exc
