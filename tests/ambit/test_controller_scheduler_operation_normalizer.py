from __future__ import annotations

from tests.ambit.test_controller_scheduler_operation import operation

from src.ambit.controller_scheduler_operation_normalizer import (
    normalize_controller_scheduler_operation,
    scheduler_operation_clock_domain,
)
from src.ambit.schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from src.ambit.schemas.operation_records import (
    CorrelationStatus,
    InitiatorType,
    Operation,
    OperationOutcome,
    ResourceType,
)


def test_submit_normalization_preserves_claim_without_promoting_scheduler_truth() -> None:
    source = operation()
    value = normalize_controller_scheduler_operation(
        source, artifact_id="controller-scheduler-operation"
    )
    assert value.operation is Operation.SCHEDULER_SUBMIT
    assert value.outcome is OperationOutcome.SUCCEEDED
    assert value.initiator.initiator_type is InitiatorType.CONTROLLER
    assert value.initiator.observed_identity == source.controller_observed_identity
    assert value.initiator.canonical_identity is None
    assert value.resource.resource_type is ResourceType.SCHEDULER
    assert value.resource.observed_identity == "slurm-cluster-claim:white-lion"
    assert value.resource.canonical_identity is None
    assert value.correlation_status is CorrelationStatus.SINGLE_SOURCE
    assert value.result_code == "exit:0;claimed-job:14154"
    assert value.envelope.observed_monotonic_time_ns == source.started_monotonic_ns
    assert value.envelope.source_sequence == source.source_sequence


def test_query_normalization_retains_claimed_target_as_observed_only() -> None:
    source = operation(kind=ControllerSchedulerOperationKind.QUERY)
    value = normalize_controller_scheduler_operation(
        source, artifact_id="controller-scheduler-operation"
    )
    assert value.operation is Operation.SCHEDULER_QUERY
    assert value.resource.resource_type is ResourceType.SLURM_JOB
    assert value.resource.observed_identity == "slurm-job-claim:white-lion:14154"
    assert value.resource.canonical_identity is None


def test_cancel_normalization_targets_only_the_claimed_job() -> None:
    source = operation(kind=ControllerSchedulerOperationKind.CANCEL)
    value = normalize_controller_scheduler_operation(
        source, artifact_id="controller-scheduler-operation"
    )
    assert value.operation is Operation.SCHEDULER_CANCEL
    assert value.resource.resource_type is ResourceType.SLURM_JOB
    assert value.resource.observed_identity == "slurm-job-claim:white-lion:14154"


def test_unknown_attempt_stays_attempted_with_unknown_result() -> None:
    source = operation(outcome=ControllerSchedulerOperationOutcome.UNKNOWN)
    value = normalize_controller_scheduler_operation(
        source, artifact_id="controller-scheduler-operation"
    )
    assert value.outcome is OperationOutcome.UNKNOWN
    assert value.result_code is None


def test_scheduler_authority_clock_never_aliases_legacy_boot_labels() -> None:
    from dataclasses import replace
    from src.ambit.schemas.controller_scheduler_operation import CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01
    source = operation()
    assert scheduler_operation_clock_domain(source) == "linux-boottime:" + source.boot_id
    legacy = replace(source, schema_version=CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01,
                     clock_source=None, clock_domain_id="linux-boot:" + source.boot_id)
    unknown = scheduler_operation_clock_domain(legacy)
    assert unknown.startswith("unqualified-clock-sha256:")
    assert unknown != scheduler_operation_clock_domain(replace(legacy, operation_id="another-operation"))
