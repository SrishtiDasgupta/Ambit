from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.production_apptainer_capture_run import (
    PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
    ProductionApptainerCaptureRunError,
    materialize_production_apptainer_capture,
    verify_production_apptainer_capture,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadRelease,
)
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorTerminalDisposition,
)
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_channel_precondition import (
    production_channel_precondition_receipt_sha256,
    write_production_channel_precondition_receipt,
)
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_release,
    write_production_workload_ready,
    write_production_workload_release,
)
from src.ambit.storage.json_production_workload_execution import (
    write_production_workload_execution_observation,
)

from .test_json_production_workload_barrier import preconditions
from .test_production_apptainer_precondition import arrange, observation


def prepared(
    tmp_path: Path,
    *,
    termination: ProductionWorkloadTermination = ProductionWorkloadTermination.EXITED,
):
    verifier, context = arrange(tmp_path, observation())
    receipt = verifier.verify(context)
    receipts = tmp_path / "preconditions"
    receipts.mkdir(mode=0o700)
    write_production_channel_precondition_receipt(
        receipts / "apptainer.json", receipt
    )
    write_production_workload_ready(tmp_path / "workload-ready.json", context.ready)
    channel_preconditions = tuple(
        ProductionChannelPrecondition(
            channel=item.channel,
            evidence_sha256=(
                production_channel_precondition_receipt_sha256(receipt)
                if item.channel is SensorChannel.APPTAINER
                else item.evidence_sha256
            ),
        )
        for item in preconditions()
    )
    released = ProductionWorkloadRelease(
        run_id=context.ready.run_id,
        nonce=context.ready.nonce,
        created_at_utc=context.ready.created_at_utc + timedelta(seconds=1),
        subject_sha256=receipt.subject_sha256,
        compatibility_epoch_id=context.compatibility_manifest.compatibility_epoch_id,
        compatibility_manifest_sha256=context.compatibility_manifest_sha256,
        sif_sha256=context.ready.sif_sha256,
        command_argv=("/opt/ambit/workload", "--input", "/run/input.csv"),
        command_argv_sha256=context.ready.command_argv_sha256,
        channel_preconditions=channel_preconditions,
    )
    write_production_workload_release(tmp_path / "workload-release.json", released)
    compatibility_path = tmp_path / "compatibility-manifest.json"
    compatibility_path.write_bytes(
        encode_compatibility_manifest(context.compatibility_manifest)
    )
    if termination is ProductionWorkloadTermination.EXITED:
        exit_code, reason_code = 17, None
    elif termination is ProductionWorkloadTermination.TIMED_OUT:
        exit_code, reason_code = None, "workload-timeout"
    else:
        exit_code, reason_code = None, "workload-wait-failed"
    workload = ProductionWorkloadExecutionObservation(
        run_id=released.run_id,
        workload_release_sha256=hashlib.sha256(
            encode_production_workload_release(released)
        ).hexdigest(),
        observed_at_utc=released.created_at_utc + timedelta(seconds=1),
        termination=termination,
        exit_code=exit_code,
        reason_code=reason_code,
    )
    workload_path = tmp_path / "terminal" / "workload-execution.json"
    workload_path.parent.mkdir(mode=0o700)
    write_production_workload_execution_observation(workload_path, workload)
    return context, receipt, released, workload, compatibility_path


def test_production_native_apptainer_capture_replays_release_chain(
    tmp_path: Path,
) -> None:
    context, receipt, released, workload, compatibility = prepared(tmp_path)
    output = tmp_path / "terminal-apptainer"

    created = materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=output,
    )
    verified = verify_production_apptainer_capture(output)

    assert verified == created
    assert created.run_id == released.run_id
    assert created.outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert created.outcome.observed_records == 1
    assert created.outcome.evidence_artifact_ids == (
        PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01
    )
    assert workload.exit_code == 17
    assert {item.artifact_id for item in receipt.artifacts} == {
        item[0] for item in created.precondition_artifact_sha256
    }
    assert context.ready.subject.job_id == 14156


def test_timeout_is_invocation_evidence_not_task_success(
    tmp_path: Path,
) -> None:
    prepared(tmp_path, termination=ProductionWorkloadTermination.TIMED_OUT)

    created = materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=tmp_path / "terminal-apptainer",
    )

    assert created.outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert created.outcome.reason_code is None


def test_wait_failure_produces_failed_channel_without_erasing_evidence(
    tmp_path: Path,
) -> None:
    prepared(
        tmp_path,
        termination=ProductionWorkloadTermination.OBSERVATION_FAILED,
    )

    created = materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=tmp_path / "terminal-apptainer",
    )

    assert created.outcome.disposition is SensorTerminalDisposition.FAILED
    assert created.outcome.reason_code == "apptainer-terminal-observation-failed"
    assert (created.directory / "workload-execution.json").is_file()


def test_capture_verifier_rejects_artifact_tampering(
    tmp_path: Path,
) -> None:
    prepared(tmp_path)
    output = tmp_path / "terminal-apptainer"
    materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=output,
    )
    target = output / "workload-release.json"
    target.write_bytes(target.read_bytes().replace(b"/run/input.csv", b"/run/other.csv"))

    with pytest.raises(ProductionApptainerCaptureRunError):
        verify_production_apptainer_capture(output)


def test_capture_verifier_rejects_an_extra_symlink(tmp_path: Path) -> None:
    prepared(tmp_path)
    output = tmp_path / "terminal-apptainer"
    materialize_production_apptainer_capture(
        coordination_root=tmp_path,
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=output,
    )
    (output / "substitution").symlink_to(output / "workload-release.json")

    with pytest.raises(
        ProductionApptainerCaptureRunError,
        match="contains a symlink",
    ):
        verify_production_apptainer_capture(output)


def test_capture_rejects_precondition_digest_substitution(tmp_path: Path) -> None:
    prepared(tmp_path)
    receipt_path = tmp_path / "preconditions" / "apptainer.json"
    payload = receipt_path.read_bytes()
    receipt_path.write_bytes(payload.replace(b'"subject_sha256":"', b'"subject_sha256":"f'))

    with pytest.raises(ProductionApptainerCaptureRunError):
        materialize_production_apptainer_capture(
            coordination_root=tmp_path,
            compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
            workload_observation_relative_path="terminal/workload-execution.json",
            destination=tmp_path / "terminal-apptainer",
        )
