from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_process_scope_normalizer import (
    PilotProcessScopeEvidence,
    PilotProcessScopeNormalizationError,
    ProcessScopeRole,
    normalize_pilot_process_scope,
)
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)


RUN_ID = "ambit-identity-pilot-test-001"
SENSOR_ID = "process-sensor:11111111-1111-4111-8111-111111111111"
BOOT_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = 14135
JOB_ROOT_ID = 23_321
JOB_BATCH_ID = 23_531
WORKLOAD_STEP_ID = 23_741
UNKNOWN_DESCENDANT_ID = 23_657
JOB_ROOT = "/system.slice/slurmstepd.scope/job_14135"
JOB_BATCH = f"{JOB_ROOT}/step_batch/user/task_0"
WORKLOAD_STEP = f"{JOB_ROOT}/step_0/user/task_0"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def evidence(**changes: object) -> PilotProcessScopeEvidence:
    values = {
        "run_id": RUN_ID,
        "cluster_name": "white-lion",
        "node_name": "white-lion-node1",
        "boot_id": BOOT_ID,
        "job_id": JOB_ID,
        "step_id": f"{JOB_ID}.0",
        "job_root_cgroup_id": JOB_ROOT_ID,
        "job_root_cgroup_path": JOB_ROOT,
        "job_batch_cgroup_id": JOB_BATCH_ID,
        "job_batch_cgroup_path": JOB_BATCH,
        "workload_step_cgroup_id": WORKLOAD_STEP_ID,
        "workload_step_cgroup_path": WORKLOAD_STEP,
        "process_stream_sha256": SHA_A,
        "job_verification_sha256": SHA_B,
        "step_verification_sha256": SHA_C,
    }
    values.update(changes)
    return PilotProcessScopeEvidence(**values)


def context(**changes: object) -> ProcessSensorContext:
    values = {
        "sensor_instance_id": SENSOR_ID,
        "cluster_name": "white-lion",
        "node_name": "white-lion-node1",
        "collector_pid": 50_000,
        "collector_euid": 0,
        "boot_id": BOOT_ID,
        "sensor_name": "ambit-process-lifecycle-sensor",
        "sensor_version": "0.1",
        "sensor_binary_sha256": "d" * 64,
        "kernel_release": "5.15.0-194-generic",
        "btf_sha256": "e" * 64,
        "scope_type": ProcessSensorScopeType.CGROUP_V2,
        "scope_match": ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        "ring_buffer_capacity_bytes": 262_144,
        "drain_interval_microseconds": 100_000,
        "target_cgroup_id": JOB_ROOT_ID,
        "target_cgroup_path": f"/sys/fs/cgroup{JOB_ROOT}",
        "started_at_utc": datetime(2026, 10, 6, tzinfo=timezone.utc),
        "started_boot_ns": 1_000,
    }
    values.update(changes)
    return ProcessSensorContext(**values)


def health(
    status: ProcessSensorStatus,
    *,
    events: int,
    losses: int = 0,
) -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=status,
        boot_ns=1_000 + events + 1,
        kernel_events_observed=events + losses,
        ring_events_submitted=events,
        ring_reservation_failures=losses,
        userspace_events_received=events,
        abi_records_rejected=0,
        events_written=events,
        userspace_write_failures=0,
        error_code=("ring-reservation-loss" if status is ProcessSensorStatus.FAILED else None),
    )


def started() -> ProcessSensorHealth:
    return health(ProcessSensorStatus.STARTED, events=0)


def event(
    sequence: int,
    cgroup_id: int,
    *,
    kind: ProcessEventKind = ProcessEventKind.EXEC,
) -> ProcessLifecycleEvent:
    common = ProcessEventCommon(
        sensor_instance_id=SENSOR_ID,
        sequence=sequence,
        boot_ns=1_000 + sequence,
        cpu=0,
        cgroup_id=cgroup_id,
        pid=1_000 + sequence,
        tgid=1_000 + sequence,
        uid=39_200_065,
        gid=39_200_065,
        comm=b"process",
    )
    payload = {
        ProcessEventKind.FORK: ForkEvent(
            parent_pid=1_000 + sequence,
            child_pid=2_000 + sequence,
            parent_comm=b"parent",
            child_comm=b"child",
        ),
        ProcessEventKind.EXEC: ExecEvent(
            pid=1_000 + sequence,
            old_pid=1_000 + sequence,
            filename=b"/bin/true",
            filename_truncated=False,
        ),
        ProcessEventKind.EXIT: ExitEvent(
            pid=1_000 + sequence,
            comm=b"process",
            priority=120,
        ),
    }[kind]
    return ProcessLifecycleEvent(common, kind, payload)


def clean_stream(
    *events: ProcessLifecycleEvent,
) -> tuple[ProcessSensorContext | ProcessSensorHealth | ProcessLifecycleEvent, ...]:
    return (
        context(),
        started(),
        *events,
        health(ProcessSensorStatus.STOPPED, events=len(events)),
    )


def test_every_event_is_accounted_for_by_exact_cgroup_identity() -> None:
    records = clean_stream(
        event(1, JOB_ROOT_ID, kind=ProcessEventKind.FORK),
        event(2, JOB_BATCH_ID),
        event(3, WORKLOAD_STEP_ID),
        event(4, UNKNOWN_DESCENDANT_ID, kind=ProcessEventKind.EXIT),
    )

    result = normalize_pilot_process_scope(evidence(), records)

    assert [item.scope_role for item in result.events] == [
        ProcessScopeRole.VERIFIED_JOB_ROOT,
        ProcessScopeRole.VERIFIED_BATCH_SCOPE,
        ProcessScopeRole.VERIFIED_WORKLOAD_STEP,
        ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT,
    ]
    assert [item.source_sequence for item in result.events] == [1, 2, 3, 4]
    assert result.event_count == 4
    assert sum(item.event_count for item in result.role_counts) == 4


def test_unknown_descendant_is_not_relabelled_from_comm_uid_or_event_kind() -> None:
    observed = event(1, UNKNOWN_DESCENDANT_ID)
    observed = replace(
        observed,
        common=replace(observed.common, uid=0, gid=0, comm=b"slurmstepd"),
    )

    result = normalize_pilot_process_scope(evidence(), clean_stream(observed))

    assert result.events[0].scope_role is ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT
    assert not hasattr(result.events[0], "is_platform")
    assert not hasattr(result.events[0], "authority_classification")


@pytest.mark.parametrize(
    "changed_context",
    [
        context(cluster_name="other-cluster"),
        context(node_name="white-lion-node2"),
        context(boot_id="33333333-3333-4333-8333-333333333333"),
        context(target_cgroup_id=99_999),
        context(target_cgroup_path="/sys/fs/cgroup/system.slice/job_14135"),
        context(scope_match=ProcessSensorScopeMatch.EXACT),
    ],
)
def test_sensor_context_must_match_the_verified_job_scope_exactly(
    changed_context: ProcessSensorContext,
) -> None:
    records = (
        changed_context,
        started(),
        event(1, WORKLOAD_STEP_ID),
        health(ProcessSensorStatus.STOPPED, events=1),
    )

    with pytest.raises(PilotProcessScopeNormalizationError, match="context"):
        normalize_pilot_process_scope(evidence(), records)


def test_unclean_or_incomplete_stream_cannot_be_normalized() -> None:
    failed = health(ProcessSensorStatus.FAILED, events=1, losses=1)

    with pytest.raises(PilotProcessScopeNormalizationError, match="clean terminal"):
        normalize_pilot_process_scope(
            evidence(),
            (context(), started(), event(1, WORKLOAD_STEP_ID), failed),
        )


@pytest.mark.parametrize(
    "change",
    [
        {"job_batch_cgroup_id": WORKLOAD_STEP_ID},
        {"job_root_cgroup_id": JOB_BATCH_ID},
        {"job_batch_cgroup_path": f"{JOB_ROOT}/wrong"},
        {"workload_step_cgroup_path": "/other/job_14135/step_0/user/task_0"},
        {"step_id": "14136.0"},
    ],
)
def test_verified_scope_evidence_rejects_ambiguous_or_inconsistent_identity(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        evidence(**change)


def test_result_binds_all_three_source_digests_without_claiming_a_container() -> None:
    result = normalize_pilot_process_scope(
        evidence(), clean_stream(event(1, WORKLOAD_STEP_ID))
    )

    assert result.process_stream_sha256 == SHA_A
    assert result.job_verification_sha256 == SHA_B
    assert result.step_verification_sha256 == SHA_C
    assert not hasattr(result, "container_identity")
    assert not hasattr(result, "contract_classification")


def test_normalized_result_is_immutable() -> None:
    result = normalize_pilot_process_scope(
        evidence(), clean_stream(event(1, WORKLOAD_STEP_ID))
    )

    with pytest.raises(FrozenInstanceError):
        result.event_count = 2  # type: ignore[misc]
