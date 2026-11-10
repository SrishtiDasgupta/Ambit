from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.controller_scheduler_operation import (
    CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01,
    CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02,
    ControllerSchedulerOperation,
    ControllerSchedulerOperationError,
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.storage.json_controller_scheduler_operation import (
    decode_controller_scheduler_operation,
    encode_controller_scheduler_operation,
)


def operation(
    *, kind: ControllerSchedulerOperationKind = ControllerSchedulerOperationKind.SUBMIT,
    outcome: ControllerSchedulerOperationOutcome = ControllerSchedulerOperationOutcome.SUCCEEDED,
) -> ControllerSchedulerOperation:
    query = kind is not ControllerSchedulerOperationKind.SUBMIT
    completed = outcome is not ControllerSchedulerOperationOutcome.UNKNOWN
    return ControllerSchedulerOperation(
        schema_version=CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02,
        run_id="production-run-001",
        operation_id="scheduler-operation-000001",
        source_sequence=1,
        source_host="white-lion-login",
        boot_id="12345678-1234-1234-1234-123456789abc",
        clock_domain_id="linux-boottime:12345678-1234-1234-1234-123456789abc",
        controller_pid=4000,
        controller_process_start_ticks=9000,
        controller_observed_identity=(
            "linux-process:12345678-1234-1234-1234-123456789abc:4000:9000"
        ),
        gateway_pid=4100,
        gateway_process_start_ticks=9100,
        gateway_observed_identity=(
            "linux-process:12345678-1234-1234-1234-123456789abc:4100:9100"
        ),
        decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
        decision_source_identity="bounded-controller:0.1",
        operation=kind,
        scheduler_cluster="white-lion",
        target_job_id=14154 if query else None,
        command_path=(
            "/usr/bin/sbatch"
            if not query
            else "/usr/bin/scancel"
            if kind is ControllerSchedulerOperationKind.CANCEL
            else "/usr/bin/scontrol"
        ),
        command_sha256="a" * 64,
        argv=(
            "/usr/bin/sbatch",
            "--parsable",
            "/private/run/job.sbatch",
        )
        if not query
        else ("/usr/bin/scancel", "14154")
        if kind is ControllerSchedulerOperationKind.CANCEL
        else ("/usr/bin/scontrol", "show", "job", "14154", "--json"),
        started_monotonic_ns=1_000,
        finished_monotonic_ns=2_000 if completed else None,
        outcome=outcome,
        exit_code=(0 if outcome is ControllerSchedulerOperationOutcome.SUCCEEDED else 1)
        if completed
        else None,
        stdout_size_bytes=6 if completed else None,
        stdout_sha256="b" * 64 if completed else None,
        stderr_size_bytes=0 if completed else None,
        stderr_sha256="c" * 64 if completed else None,
        claimed_submitted_job_id=(
            14154
            if not query
            and outcome is ControllerSchedulerOperationOutcome.SUCCEEDED
            else None
        ),
    )


def test_controller_scheduler_operation_round_trip_is_canonical() -> None:
    value = operation()
    payload = encode_controller_scheduler_operation(value)
    assert decode_controller_scheduler_operation(payload) == value
    assert encode_controller_scheduler_operation(
        decode_controller_scheduler_operation(payload)
    ) == payload


def test_current_scheduler_source_requires_explicit_clock_primitive() -> None:
    value = operation()
    assert value.clock_source == "CLOCK_BOOTTIME"
    assert b'"clock_source":"CLOCK_BOOTTIME"' in encode_controller_scheduler_operation(value)
    for change in ({"clock_source": None}, {"clock_source": "CLOCK_MONOTONIC"},
                   {"clock_domain_id": "linux-boot:" + value.boot_id}):
        with pytest.raises(ControllerSchedulerOperationError, match="clock"):
            replace(value, **change)


def test_legacy_source_decodes_without_inventing_clock_provenance() -> None:
    legacy = replace(operation(), schema_version=CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V01,
                     clock_source=None, clock_domain_id="linux-boot:" + operation().boot_id)
    payload = encode_controller_scheduler_operation(legacy)
    assert b'"clock_source"' not in payload
    assert decode_controller_scheduler_operation(payload) == legacy


def test_unknown_attempt_preserves_started_operation_without_completion() -> None:
    value = operation(outcome=ControllerSchedulerOperationOutcome.UNKNOWN)
    assert value.finished_monotonic_ns is None
    assert value.exit_code is None
    assert value.claimed_submitted_job_id is None


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("controller_observed_identity", "linux-process:wrong"),
        ("gateway_observed_identity", "linux-process:wrong"),
        ("clock_domain_id", "linux-boot:wrong"),
        ("target_job_id", 14154),
        ("finished_monotonic_ns", 999),
        ("stdout_sha256", None),
        ("exit_code", False),
    ),
)
def test_submit_rejects_cross_wired_or_incomplete_content(
    field: str, value: object
) -> None:
    with pytest.raises(ControllerSchedulerOperationError):
        replace(operation(), **{field: value})


def test_query_requires_target_and_forbids_submitted_job_claim() -> None:
    query = operation(kind=ControllerSchedulerOperationKind.QUERY)
    with pytest.raises(ControllerSchedulerOperationError):
        replace(query, target_job_id=None)
    with pytest.raises(ControllerSchedulerOperationError):
        replace(query, claimed_submitted_job_id=14155)


def test_cancel_requires_target_and_never_claims_submission() -> None:
    cancel = operation(kind=ControllerSchedulerOperationKind.CANCEL)
    assert cancel.target_job_id == 14154
    with pytest.raises(ControllerSchedulerOperationError):
        replace(cancel, target_job_id=None)
    with pytest.raises(ControllerSchedulerOperationError):
        replace(cancel, claimed_submitted_job_id=14155)


def test_decoder_rejects_unknown_fields() -> None:
    payload = encode_controller_scheduler_operation(operation())
    with pytest.raises(ControllerSchedulerOperationError):
        decode_controller_scheduler_operation(
            payload[:-2] + b',"unexpected":true}\n'
        )
