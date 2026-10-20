"""Derive production task/process and Apptainer identities from one lifecycle."""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .pilot_process_scope_normalizer import (
    PilotProcessScopeNormalization,
    ProcessScopeEventAttribution,
    ProcessScopeRole,
    ProcessScopeRoleCount,
)
from .pilot_task_ancestry_normalizer import (
    VerifiedProcessAnchor,
    normalize_pilot_task_ancestry,
)
from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
    project_pilot_tasks_and_processes,
)
from .production_apptainer_precondition import (
    PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01,
    PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01,
)
from .production_apptainer_capture_run import (
    PRODUCTION_APPTAINER_CAPTURE_MANIFEST_SCHEMA_V01,
)
from .production_workload_barrier import validate_production_workload_release
from .schemas.apptainer_invocation import (
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
    ApptainerInvocationObservation,
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)
from .schemas.process_sensor_records import (
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
)
from .storage.json_pilot_task_ancestry import encode_pilot_task_ancestry
from .storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
)


class ProductionRuntimeIdentityError(ValueError):
    """Raised when same-run evidence cannot support strong runtime identities."""


@dataclass(frozen=True)
class ProductionRuntimeIdentityDerivation:
    projection: PilotTaskProcessProjection
    invocation: ApptainerInvocationObservation


def _digest(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ProductionRuntimeIdentityError(f"{field} must be SHA-256")
    return value


def _clean_process_stream(
    records: Iterable[ProcessSensorRecord],
) -> tuple[ProcessSensorRecord, ...]:
    try:
        stream = validate_process_sensor_stream(records)
    except (TypeError, ValueError) as exc:
        raise ProductionRuntimeIdentityError("process stream is invalid") from exc
    events = tuple(
        item for item in stream if isinstance(item, ProcessLifecycleEvent)
    )
    terminal = stream[-1]
    if (
        not isinstance(terminal, ProcessSensorHealth)
        or terminal.status is not ProcessSensorStatus.STOPPED
        or terminal.ring_reservation_failures != 0
        or terminal.abi_records_rejected != 0
        or terminal.userspace_write_failures != 0
        or terminal.kernel_events_observed != len(events)
        or terminal.ring_events_submitted != len(events)
        or terminal.userspace_events_received != len(events)
        or terminal.events_written != len(events)
    ):
        raise ProductionRuntimeIdentityError(
            "runtime identity requires a clean complete process stream"
        )
    return stream


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ProductionRuntimeIdentityError(f"{field} is invalid")
    return value


def derive_production_runtime_identity(
    *,
    process_records: Iterable[ProcessSensorRecord],
    process_stream_sha256: str,
    workload_ready_sha256: str,
    ready: ProductionWorkloadReady,
    release: ProductionWorkloadRelease,
    active_observation: Mapping[str, object],
    launch_plan: Mapping[str, object],
    apptainer_manifest_sha256: str,
) -> ProductionRuntimeIdentityDerivation:
    """Project one verified gate lifetime and its same-run process stream."""

    process_digest = _digest(process_stream_sha256, "process stream digest")
    ready_digest = _digest(workload_ready_sha256, "workload-ready digest")
    apptainer_digest = _digest(
        apptainer_manifest_sha256, "Apptainer manifest digest"
    )
    if not isinstance(ready, ProductionWorkloadReady) or not isinstance(
        release, ProductionWorkloadRelease
    ):
        raise ProductionRuntimeIdentityError("workload barrier is invalid")
    try:
        validate_production_workload_release(ready, release)
    except (TypeError, ValueError) as exc:
        raise ProductionRuntimeIdentityError(
            "workload barrier chain disagrees"
        ) from exc
    stream = _clean_process_stream(process_records)
    context = stream[0]
    assert isinstance(context, ProcessSensorContext)
    subject = ready.subject
    if (
        subject.pid != subject.tgid
        or context.cluster_name != subject.cluster_name
        or context.node_name != subject.node_name
        or context.boot_id != subject.boot_id
        or context.scope_type is not ProcessSensorScopeType.CGROUP_V2
        or context.scope_match is not ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        or context.target_cgroup_id != subject.cgroup_id
        or context.target_cgroup_path != f"/sys/fs/cgroup{subject.cgroup_path}"
    ):
        raise ProductionRuntimeIdentityError(
            "process stream and production runtime subject disagree"
        )

    active = _mapping(active_observation, "active Apptainer observation")
    launch = _mapping(launch_plan, "Apptainer launch plan")
    processes = active.get("processes")
    if (
        active.get("schema_version") != PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01
        or active.get("run_id") != ready.run_id
        or active.get("cluster_name") != subject.cluster_name
        or active.get("job_id") != subject.job_id
        or active.get("step_id") != subject.step_id
        or active.get("node_name") != subject.node_name
        or active.get("gate_pid") != subject.pid
        or not isinstance(processes, list)
        or not processes
        or not isinstance(processes[0], Mapping)
        or processes[0].get("pid") != subject.pid
        or processes[0].get("process_start_ticks")
        != subject.process_start_ticks
        or processes[0].get("executable_sha256") != subject.executable_sha256
    ):
        raise ProductionRuntimeIdentityError(
            "active Apptainer observation and runtime subject disagree"
        )
    if (
        launch.get("schema_version") != PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01
        or launch.get("run_id") != ready.run_id
        or launch.get("launcher_pid") != active.get("launcher_pid")
        or launch.get("sif_sha256") != ready.sif_sha256
        or launch.get("gate_sha256") != subject.executable_sha256
    ):
        raise ProductionRuntimeIdentityError(
            "Apptainer launch plan and runtime subject disagree"
        )

    events = tuple(
        item for item in stream if isinstance(item, ProcessLifecycleEvent)
    )
    attributed = tuple(
        ProcessScopeEventAttribution(
            source_sequence=item.common.sequence,
            event_kind=item.event_kind,
            cgroup_id=item.common.cgroup_id,
            pid=item.common.pid,
            tgid=item.common.tgid,
            uid=item.common.uid,
            gid=item.common.gid,
            scope_role=(
                ProcessScopeRole.VERIFIED_WORKLOAD_STEP
                if item.common.cgroup_id == subject.cgroup_id
                else ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT
            ),
        )
        for item in events
    )
    counts = Counter(item.scope_role for item in attributed)
    scope = PilotProcessScopeNormalization(
        run_id=ready.run_id,
        job_id=subject.job_id,
        step_id=subject.step_id,
        sensor_instance_id=context.sensor_instance_id,
        process_stream_sha256=process_digest,
        job_verification_sha256=ready_digest,
        step_verification_sha256=ready_digest,
        event_count=len(attributed),
        role_counts=tuple(
            ProcessScopeRoleCount(role, counts[role]) for role in ProcessScopeRole
        ),
        events=attributed,
    )
    try:
        ancestry = normalize_pilot_task_ancestry(
            boot_id=subject.boot_id,
            records=stream,
            scope_normalization=scope,
            verified_anchors=(
                VerifiedProcessAnchor(
                    pid=subject.tgid,
                    process_start_ticks=subject.process_start_ticks,
                    cgroup_id=subject.cgroup_id,
                    anchor_role="production-runtime-subject",
                ),
            ),
        )
        ancestry_digest = hashlib.sha256(
            encode_pilot_task_ancestry(ancestry)
        ).hexdigest()
        projection = project_pilot_tasks_and_processes(
            ancestry=ancestry,
            source_task_ancestry_sha256=ancestry_digest,
        )
    except (TypeError, ValueError) as exc:
        raise ProductionRuntimeIdentityError(
            "process stream cannot produce a complete runtime projection"
        ) from exc

    command = release.command_argv[0]
    candidates = tuple(
        item
        for item in projection.exec_observations
        if item.calling_task_pid == subject.pid
        and item.resulting_pid == subject.pid
        and item.executable_path == command
        and not item.filename_truncated
        and item.endpoint_binding_status
        is ProjectionEndpointBindingStatus.CONFIRMED
    )
    if len(candidates) != 1:
        raise ProductionRuntimeIdentityError(
            "released workload requires one confirmed gate exec"
        )
    execution = candidates[0]
    projection_payload = encode_pilot_task_process_projection(projection)
    invocation = ApptainerInvocationObservation(
        run_id=ready.run_id,
        cluster_name=subject.cluster_name,
        job_id=subject.job_id,
        step_id=subject.step_id,
        node_name=subject.node_name,
        invocation_ordinal=1,
        invocation_identity=f"apptainer-invocation-sha256:{apptainer_digest}",
        sif_sha256=ready.sif_sha256,
        command_argv_sha256=ready.command_argv_sha256,
        witness_process_identity=execution.process_vertex_id,
        worker_process_identity=execution.process_vertex_id,
        worker_task_identity=execution.task_vertex_id,
        worker_exec_sequence=execution.source_sequence,
        worker_executable_path=command,
        process_identity_strength=ApptainerProcessIdentityStrength.VERIFIED_START,
        worker_binding=ApptainerWorkerBindingKind.WITNESS_WORKER_EXEC_CONFIRMED,
        source_invocation_manifest_sha256=apptainer_digest,
        source_process_projection_sha256=hashlib.sha256(
            projection_payload
        ).hexdigest(),
        source_evidence_schema=PRODUCTION_APPTAINER_CAPTURE_MANIFEST_SCHEMA_V01,
        source_process_projection_schema=projection.schema_version,
        schema_version=APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
    )
    return ProductionRuntimeIdentityDerivation(projection, invocation)
