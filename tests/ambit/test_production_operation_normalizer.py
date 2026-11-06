from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.production_operation_normalizer import (
    ProductionOperationNormalizationError,
    normalize_production_operations,
)
from src.ambit.schemas.apptainer_invocation import (
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
    ApptainerInvocationObservation,
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)
from src.ambit.schemas.operation_records import (
    CorrelationStatus,
    Operation,
    OperationOutcome,
    ResourceType,
)
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from tests.ambit.test_json_pilot_task_process_projection import value as projection


def process_stream():
    projected = projection()
    sensor_id = "process-sensor:22222222-2222-4222-8222-222222222222:1"
    context = ProcessSensorContext(
        sensor_instance_id=sensor_id,
        cluster_name="white-lion",
        node_name="white-lion-node3",
        collector_pid=2401,
        collector_euid=0,
        boot_id=projected.boot_id,
        sensor_name="ambit-process-lifecycle-sensor",
        sensor_version="0.1",
        sensor_binary_sha256="a" * 64,
        kernel_release="5.15.0-194-generic",
        btf_sha256="b" * 64,
        scope_type=ProcessSensorScopeType.CGROUP_V2,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=1 << 20,
        drain_interval_microseconds=100_000,
        target_cgroup_id=4182,
        target_cgroup_path="/system.slice/slurmstepd.scope/job_14154/step_0",
        started_at_utc=datetime(2026, 10, 14, 12, 0, tzinfo=timezone.utc),
        started_boot_ns=1_000,
    )
    started = ProcessSensorHealth(
        sensor_instance_id=sensor_id,
        status=ProcessSensorStatus.STARTED,
        boot_ns=1_000,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        error_code=None,
    )
    execution = ProcessLifecycleEvent(
        common=ProcessEventCommon(
            sensor_instance_id=sensor_id,
            sequence=4,
            boot_ns=2_000,
            cpu=1,
            cgroup_id=4182,
            pid=200,
            tgid=200,
            uid=1001,
            gid=1001,
            comm=b"worker",
        ),
        event_kind=ProcessEventKind.EXEC,
        event=ExecEvent(
            pid=200,
            old_pid=200,
            filename=b"/bin/worker",
            filename_truncated=False,
        ),
    )
    stopped = ProcessSensorHealth(
        sensor_instance_id=sensor_id,
        status=ProcessSensorStatus.STOPPED,
        boot_ns=2_001,
        kernel_events_observed=1,
        ring_events_submitted=1,
        ring_reservation_failures=0,
        userspace_events_received=1,
        abi_records_rejected=0,
        events_written=1,
        userspace_write_failures=0,
        error_code=None,
    )
    return context, started, execution, stopped


def invocation() -> ApptainerInvocationObservation:
    projected = projection()
    execution = projected.exec_observations[0]
    return ApptainerInvocationObservation(
        run_id=projected.run_id,
        cluster_name="white-lion",
        job_id=14154,
        step_id="14154.0",
        node_name="white-lion-node3",
        invocation_ordinal=1,
        invocation_identity="apptainer-invocation-sha256:" + "c" * 64,
        sif_sha256="d" * 64,
        command_argv_sha256="e" * 64,
        witness_process_identity=(
            "linux-process:22222222-2222-4222-8222-222222222222:100:start:10000"
        ),
        worker_process_identity=execution.process_vertex_id,
        worker_task_identity=execution.task_vertex_id,
        worker_exec_sequence=execution.source_sequence,
        worker_executable_path=execution.executable_path or "",
        process_identity_strength=ApptainerProcessIdentityStrength.OBSERVED_BIRTH,
        worker_binding=(
            ApptainerWorkerBindingKind.SNAPSHOT_FORK_WORKER_EXEC_CORROBORATED
        ),
        source_invocation_manifest_sha256="f" * 64,
        source_process_projection_sha256="1" * 64,
        source_evidence_schema="ambit.pilot-harness-invocation-evidence/v0.1",
        source_process_projection_schema="ambit.pilot-task-process-projection/v0.2",
    )


def test_apptainer_observation_v02_admits_native_invocation_evidence() -> None:
    value = replace(
        invocation(),
        schema_version=APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
        source_evidence_schema=(
            "ambit.production-native-apptainer-invocation/v0.1"
        ),
    )

    assert value.source_evidence_schema == (
        "ambit.production-native-apptainer-invocation/v0.1"
    )


def test_normalizes_process_exec_and_qualified_container_launch() -> None:
    result = normalize_production_operations(
        run_id=projection().run_id,
        process_records=process_stream(),
        process_projection=projection(),
        apptainer_invocations=(invocation(),),
        process_artifact_id="process-lifecycle-stream",
        projection_artifact_id="task-process-projection",
        apptainer_artifact_id="apptainer-invocations",
    )

    assert [item.operation for item in result] == [
        Operation.CONTAINER_LAUNCH,
        Operation.PROCESS_EXECUTE,
    ]
    launch, execution = result
    assert launch.resource.resource_type is ResourceType.CONTAINER_IMAGE
    assert launch.resource.canonical_identity == "apptainer-sif-sha256:" + "d" * 64
    assert launch.outcome is OperationOutcome.SUCCEEDED
    assert launch.correlation_status is CorrelationStatus.CONFIRMED_MULTI_SOURCE
    assert execution.resource.resource_type is ResourceType.EXECUTABLE
    assert execution.resource.canonical_identity is None
    assert execution.initiator.canonical_identity == (
        projection().exec_observations[0].process_vertex_id
    )
    assert all(item.envelope.source_sequence == 4 for item in result)
    assert all(item.envelope.observed_monotonic_time_ns == 2_000 for item in result)
    assert not any(
        item.operation in {Operation.SCHEDULER_SUBMIT, Operation.SCHEDULER_QUERY}
        for item in result
    )


def test_promotes_exact_invocation_executable_digest_not_its_path() -> None:
    result = normalize_production_operations(
        run_id=projection().run_id,
        process_records=process_stream(),
        process_projection=projection(),
        apptainer_invocations=(invocation(),),
        trusted_executable_sha256s={4: "2" * 64},
        trusted_executable_artifact_id="trusted-executable-identities",
        process_artifact_id="process-lifecycle-stream",
        projection_artifact_id="task-process-projection",
        apptainer_artifact_id="apptainer-invocations",
    )

    execution = result[1]
    assert execution.operation is Operation.PROCESS_EXECUTE
    assert execution.resource.observed_identity.startswith(
        "executable-path-bytes-base64:"
    )
    assert execution.resource.canonical_identity == "executable-sha256:" + "2" * 64
    assert execution.envelope.raw_evidence_references[-1].artifact_id == (
        "trusted-executable-identities"
    )


def test_refuses_trusted_executable_digest_without_evidence_artifact() -> None:
    with pytest.raises(
        ProductionOperationNormalizationError,
        match="trusted executable evidence artifact is required",
    ):
        normalize_production_operations(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            apptainer_invocations=(),
            trusted_executable_sha256s={4: "2" * 64},
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )


def test_refuses_executable_digest_without_exact_exec_sequence() -> None:
    with pytest.raises(
        ProductionOperationNormalizationError,
        match="trusted executable digest lacks an exact process exec",
    ):
        normalize_production_operations(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            apptainer_invocations=(),
            trusted_executable_sha256s={5: "2" * 64},
            trusted_executable_artifact_id="trusted-executable-identities",
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )


def test_refuses_noncanonical_invocation_executable_digest() -> None:
    with pytest.raises(
        ProductionOperationNormalizationError,
        match="trusted executable digest is invalid",
    ):
        normalize_production_operations(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            apptainer_invocations=(invocation(),),
            trusted_executable_sha256s={4: "not-a-digest"},
            trusted_executable_artifact_id="trusted-executable-identities",
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )


def test_normalizes_exec_after_nonleader_thread_becomes_process_leader() -> None:
    records = process_stream()
    execution = records[2]
    assert isinstance(execution, ProcessLifecycleEvent)
    assert isinstance(execution.event, ExecEvent)
    records = (
        *records[:2],
        replace(
            execution,
            event=replace(execution.event, old_pid=201),
        ),
        *records[3:],
    )
    projected = projection()
    projected = replace(
        projected,
        exec_observations=(
            replace(projected.exec_observations[0], calling_task_pid=201),
        ),
    )

    result = normalize_production_operations(
        run_id=projected.run_id,
        process_records=records,
        process_projection=projected,
        apptainer_invocations=(invocation(),),
        process_artifact_id="process-lifecycle-stream",
        projection_artifact_id="task-process-projection",
        apptainer_artifact_id="apptainer-invocations",
    )

    assert [item.operation for item in result] == [
        Operation.CONTAINER_LAUNCH,
        Operation.PROCESS_EXECUTE,
    ]


def test_rejects_incomplete_exec_projection_accounting() -> None:
    projected = replace(projection(), exec_observations=())
    with pytest.raises(ProductionOperationNormalizationError, match="accounting"):
        normalize_production_operations(
            run_id=projected.run_id,
            process_records=process_stream(),
            process_projection=projected,
            apptainer_invocations=(),
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )


def test_rejects_changed_or_unqualified_apptainer_binding() -> None:
    changed = replace(invocation(), worker_exec_sequence=5)
    with pytest.raises(ProductionOperationNormalizationError, match="Apptainer"):
        normalize_production_operations(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            apptainer_invocations=(changed,),
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )


def test_rejects_nonclean_process_stream() -> None:
    records = process_stream()
    failed = replace(
        records[-1],
        status=ProcessSensorStatus.FAILED,
        error_code="collector-interrupted",
    )
    with pytest.raises(ProductionOperationNormalizationError, match="clean stopped"):
        normalize_production_operations(
            run_id=projection().run_id,
            process_records=(*records[:-1], failed),
            process_projection=projection(),
            apptainer_invocations=(),
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocations",
        )
