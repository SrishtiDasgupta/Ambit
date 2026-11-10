from __future__ import annotations

import hashlib
from dataclasses import replace

from src.ambit.controller_scheduler_operation_binding import (
    bind_controller_scheduler_operation,
    derive_controller_scheduler_authority_bindings,
)
from src.ambit.schemas.authority_operation_bindings import (
    AuthorityOperationBindingStatus,
)
from src.ambit.controller_scheduler_operation_normalizer import (
    normalize_controller_scheduler_operation,
)
from src.ambit.schemas.controller_scheduler_operation import (
    CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01,
    ControllerSchedulerOperationKind,
)
from src.ambit.schemas.controller_scheduler_operation_binding import (
    ControllerSchedulerOperationBindingStatus,
)
from src.ambit.schemas.operation_records import CorrelationStatus
from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
)
from src.ambit.schemas.slurm_reconciliation import (
    SlurmFinalJobEvidenceKind,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
    SlurmReconciliationResult,
)
from src.ambit.storage.json_controller_scheduler_operation import (
    encode_controller_scheduler_operation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.json_slurm_reconciliation import (
    encode_slurm_reconciliation_result,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_controller_scheduler_operation import operation
from tests.ambit.test_json_pilot_task_process_projection import value as projection


def sources(
    *,
    kind: ControllerSchedulerOperationKind = ControllerSchedulerOperationKind.SUBMIT,
):
    projected = projection()
    observed = replace(
        operation(kind=kind),
        run_id=projected.run_id,
        boot_id=projected.boot_id,
        clock_domain_id=f"linux-boottime:{projected.boot_id}",
        controller_pid=100,
        controller_process_start_ticks=10_000,
        controller_observed_identity=(
            f"linux-process:{projected.boot_id}:100:10000"
        ),
        gateway_pid=101,
        gateway_process_start_ticks=10_100,
        gateway_observed_identity=(
            f"linux-process:{projected.boot_id}:101:10100"
        ),
    )
    canonical = normalize_controller_scheduler_operation(
        observed,
        artifact_id="controller-scheduler-operation",
    )
    success = SlurmExitObservation(("COMPLETED",), 0, 0, None)
    reconciled = SlurmReconciliationResult(
        run_id=projected.run_id,
        disposition=SlurmReconciliationDisposition.CONSISTENT,
        job_identity=SlurmJobIdentity(
            SlurmJobLocator("white-lion", 14154),
            1_791_970_000,
        ),
        explicit_step_id="14154.0",
        node_names=("white-lion-node3",),
        authoritative_job_exit=success,
        authoritative_step_exit=success,
        final_job_evidence=SlurmFinalJobEvidenceKind.OBSERVED,
        source_snapshot_ids=("live-job", "live-step", "accounting", "final-job"),
        issue_codes=(),
    )
    payloads = (
        encode_controller_scheduler_operation(observed),
        encode_canonical_record(canonical),
        encode_pilot_task_process_projection(projected),
        encode_slurm_reconciliation_result(reconciled),
    )
    return observed, canonical, projected, reconciled, tuple(
        hashlib.sha256(item).hexdigest() for item in payloads
    )


def bind(
    *,
    kind: ControllerSchedulerOperationKind = ControllerSchedulerOperationKind.SUBMIT,
):
    observed, canonical, projected, reconciled, digests = sources(kind=kind)
    return bind_controller_scheduler_operation(
        observation=observed,
        operation=canonical,
        controller_projection=projected,
        slurm_reconciliation=reconciled,
        source_observation_sha256=digests[0],
        source_operation_sha256=digests[1],
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=digests[2],
        source_slurm_reconciliation_sha256=digests[3],
        source_slurm_reconciliation_report_sha256="e" * 64,
    )


def test_submit_binds_controller_task_clock_and_scheduler_job() -> None:
    result = bind()

    assert result.binding.status is (
        ControllerSchedulerOperationBindingStatus.CONFIRMED
    )
    assert result.binding.controller_task_vertex_id.startswith("linux-task:")
    assert result.binding.controller_process_vertex_id.endswith(":100:start:10000")
    assert result.binding.slurm_job_identity == "slurm-job:white-lion:14154"
    assert result.operation.initiator.canonical_identity == (
        result.binding.controller_process_vertex_id
    )
    assert result.operation.resource.canonical_identity == "slurm-cluster:white-lion"
    assert result.operation.correlation_status is CorrelationStatus.CONFIRMED_MULTI_SOURCE
    assert result.operation.envelope.cause_record_ids == (
        result.binding.source_operation_record_id,
    )
    assert len(result.operation.envelope.raw_evidence_references) == 3


def test_same_boot_does_not_upgrade_an_ambiguous_legacy_clock() -> None:
    observed, _canonical, projected, reconciled, _digests = sources()
    observed = replace(observed, schema_version=CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01,
                       clock_source=None, clock_domain_id="linux-boot:" + observed.boot_id)
    canonical = normalize_controller_scheduler_operation(observed, artifact_id="controller-scheduler-operation")
    result = bind_controller_scheduler_operation(
        observation=observed, operation=canonical, controller_projection=projected,
        slurm_reconciliation=reconciled,
        source_observation_sha256=hashlib.sha256(encode_controller_scheduler_operation(observed)).hexdigest(),
        source_operation_sha256=hashlib.sha256(encode_canonical_record(canonical)).hexdigest(),
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=hashlib.sha256(encode_pilot_task_process_projection(projected)).hexdigest(),
        source_slurm_reconciliation_sha256=hashlib.sha256(encode_slurm_reconciliation_result(reconciled)).hexdigest(),
        source_slurm_reconciliation_report_sha256="e" * 64,
    )
    assert result.binding.status is ControllerSchedulerOperationBindingStatus.UNRESOLVED
    assert result.binding.reason == "scheduler-clock-provenance-unavailable"
    assert result.binding.clock_source is None
    bindings, _support = derive_controller_scheduler_authority_bindings(
        result=result, controller_projection=projected,
        source_operation_stream_sha256=hashlib.sha256(encode_canonical_record(result.operation)).hexdigest(),
        source_controller_projection_sha256=result.binding.source_controller_projection_sha256,
    )
    assert bindings.bindings[0].clock_domain_id.startswith("unqualified-clock-sha256:")


def test_cancel_binds_to_the_target_slurm_job() -> None:
    result = bind(kind=ControllerSchedulerOperationKind.CANCEL)

    assert result.binding.status is (
        ControllerSchedulerOperationBindingStatus.CONFIRMED
    )
    assert result.binding.slurm_job_identity == "slurm-job:white-lion:14154"
    assert result.operation.resource.canonical_identity == (
        "slurm-job:white-lion:14154"
    )
    assert result.operation.correlation_status is (
        CorrelationStatus.CONFIRMED_MULTI_SOURCE
    )


def test_confirmed_scheduler_binding_adapts_to_authority_projection_input() -> None:
    observed, _, projected, _, digests = sources()
    result = bind()
    operation_payload = encode_canonical_record(result.operation)

    bindings, support = derive_controller_scheduler_authority_bindings(
        result=result,
        controller_projection=projected,
        source_operation_stream_sha256=hashlib.sha256(
            operation_payload
        ).hexdigest(),
        source_controller_projection_sha256=digests[2],
    )

    assert bindings.run_id == observed.run_id
    assert len(bindings.bindings) == 1
    authority = bindings.bindings[0]
    assert authority.status is AuthorityOperationBindingStatus.CONFIRMED_TASK
    assert authority.clock_domain_id == "linux-boottime:" + observed.boot_id
    assert authority.task_vertex_id == result.binding.controller_task_vertex_id
    assert len(authority.supporting_record_ids) == 1
    assert len(support.supports) == 1
    assert support.supports[0].record_id == authority.supporting_record_ids[0]
    assert support.supports[0].process_vertex_id == (
        result.binding.controller_process_vertex_id
    )


def test_unresolved_scheduler_binding_remains_unresolved_authority_input() -> None:
    observed, operation, projected, reconciled, digests = sources()
    result = bind_controller_scheduler_operation(
        observation=observed,
        operation=operation,
        controller_projection=projected,
        slurm_reconciliation=replace(
            reconciled,
            disposition=SlurmReconciliationDisposition.INCOMPLETE,
            issue_codes=(SlurmReconciliationIssueCode.FINAL_ACCOUNTING_MISSING,),
        ),
        source_observation_sha256=digests[0],
        source_operation_sha256=digests[1],
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=digests[2],
        source_slurm_reconciliation_sha256=digests[3],
        source_slurm_reconciliation_report_sha256="e" * 64,
    )
    operation_payload = encode_canonical_record(result.operation)

    bindings, support = derive_controller_scheduler_authority_bindings(
        result=result,
        controller_projection=projected,
        source_operation_stream_sha256=hashlib.sha256(
            operation_payload
        ).hexdigest(),
        source_controller_projection_sha256=digests[2],
    )

    assert bindings.bindings[0].status is (
        AuthorityOperationBindingStatus.UNRESOLVED_TASK
    )
    assert bindings.bindings[0].task_vertex_id is None
    assert bindings.bindings[0].supporting_record_ids == ()
    assert support.supports == ()


def test_query_binds_the_reconciled_job_as_resource() -> None:
    result = bind(kind=ControllerSchedulerOperationKind.QUERY)

    assert result.binding.status is (
        ControllerSchedulerOperationBindingStatus.CONFIRMED
    )
    assert result.operation.resource.canonical_identity == (
        "slurm-job:white-lion:14154"
    )


def test_job_disagreement_remains_explicitly_unresolved() -> None:
    observed, canonical, projected, reconciled, digests = sources()
    changed = replace(
        reconciled,
        job_identity=SlurmJobIdentity(
            SlurmJobLocator("white-lion", 99999),
            1_791_970_000,
        ),
    )

    result = bind_controller_scheduler_operation(
        observation=observed,
        operation=canonical,
        controller_projection=projected,
        slurm_reconciliation=changed,
        source_observation_sha256=digests[0],
        source_operation_sha256=digests[1],
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=digests[2],
        source_slurm_reconciliation_sha256=hashlib.sha256(
            encode_slurm_reconciliation_result(changed)
        ).hexdigest(),
        source_slurm_reconciliation_report_sha256="e" * 64,
    )

    assert result.binding.status is (
        ControllerSchedulerOperationBindingStatus.UNRESOLVED
    )
    assert result.binding.reason == "scheduler-job-identity-disagrees"
    assert result.operation == canonical


def test_inconsistent_scheduler_and_clock_mismatch_never_promote() -> None:
    observed, canonical, projected, reconciled, digests = sources(
        kind=ControllerSchedulerOperationKind.QUERY
    )
    incomplete = replace(
        reconciled,
        disposition=SlurmReconciliationDisposition.INCOMPLETE,
        issue_codes=(SlurmReconciliationIssueCode.FINAL_ACCOUNTING_MISSING,),
    )
    first = bind_controller_scheduler_operation(
        observation=observed,
        operation=canonical,
        controller_projection=projected,
        slurm_reconciliation=incomplete,
        source_observation_sha256=digests[0],
        source_operation_sha256=digests[1],
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=digests[2],
        source_slurm_reconciliation_sha256=hashlib.sha256(
            encode_slurm_reconciliation_result(incomplete)
        ).hexdigest(),
        source_slurm_reconciliation_report_sha256="e" * 64,
    )
    other_projection = replace(
        projected,
        boot_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    )
    second = bind_controller_scheduler_operation(
        observation=observed,
        operation=canonical,
        controller_projection=other_projection,
        slurm_reconciliation=reconciled,
        source_observation_sha256=digests[0],
        source_operation_sha256=digests[1],
        source_gateway_manifest_sha256="d" * 64,
        source_controller_projection_sha256=hashlib.sha256(
            encode_pilot_task_process_projection(other_projection)
        ).hexdigest(),
        source_slurm_reconciliation_sha256=digests[3],
        source_slurm_reconciliation_report_sha256="e" * 64,
    )

    assert first.binding.reason == "slurm-reconciliation-not-consistent"
    assert first.operation == canonical
    assert second.binding.reason == "controller-clock-domain-disagrees"
    assert second.operation == canonical
