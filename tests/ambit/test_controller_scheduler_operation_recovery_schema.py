from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecovery,
    ControllerSchedulerOperationRecoveryDisposition,
    ControllerSchedulerOperationRecoveryError,
    ControllerSchedulerOperationRecoveryPhase,
)
from src.ambit.storage.json_controller_scheduler_operation_recovery import (
    decode_controller_scheduler_operation_recovery,
    encode_controller_scheduler_operation_recovery,
)


def recovery() -> ControllerSchedulerOperationRecovery:
    return ControllerSchedulerOperationRecovery(
        run_id="production-run-001",
        operation_id="scheduler-operation-000001",
        source_sequence=1,
        source_partial_manifest_sha256="a" * 64,
        source_file_names=("request.json",),
        phase=ControllerSchedulerOperationRecoveryPhase.REQUEST_RECORDED,
        disposition=(
            ControllerSchedulerOperationRecoveryDisposition.INTERRUPTED_UNKNOWN
        ),
        recovered_operation_record_id="record-sha256:" + "b" * 64,
        command_completion_confirmed=False,
        original_publication_completed=False,
    )


def test_interrupted_recovery_schema_is_explicit() -> None:
    assert recovery().disposition.value == "interrupted-unknown"


def test_recovery_codec_is_canonical_and_round_trips() -> None:
    value = recovery()
    payload = encode_controller_scheduler_operation_recovery(value)
    assert decode_controller_scheduler_operation_recovery(payload) == value
    with pytest.raises(ControllerSchedulerOperationRecoveryError):
        decode_controller_scheduler_operation_recovery(payload.replace(b"\n", b" \n"))


def test_completed_disposition_requires_sealed_source_and_confirmation() -> None:
    with pytest.raises(ControllerSchedulerOperationRecoveryError):
        replace(
            recovery(),
            disposition=(
                ControllerSchedulerOperationRecoveryDisposition.COMPLETED_UNPUBLISHED
            ),
        )


def test_recovery_never_claims_original_publication() -> None:
    with pytest.raises(ControllerSchedulerOperationRecoveryError):
        replace(recovery(), original_publication_completed=True)
