from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import src.ambit.authority_observation_projection as projection_module

from src.ambit.authority_observation_projection_package import (
    materialize_authority_observation_projection,
    verify_authority_observation_projection,
)
from src.ambit.controller_scheduler_operation_binding_package import (
    ControllerSchedulerOperationBindingPackageError,
    materialize_controller_scheduler_operation_binding_package,
    verify_controller_scheduler_operation_binding_package,
)
from src.ambit.storage.json_controller_scheduler_operation import (
    encode_controller_scheduler_operation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.json_slurm_reconciliation import (
    encode_slurm_reconciliation_result,
    encode_slurm_reconciliation_run_report,
)
from src.ambit.schemas.slurm_reconciliation_run_report import (
    SlurmReconciliationRunReport,
)
from src.ambit.slurm_reconciliation_run import (
    SLURM_RECONCILER_IDENTIFIER,
    SLURM_RECONCILER_VERSION,
)
from src.ambit.storage.jsonl_canonical_records import encode_canonical_record
from tests.ambit.test_controller_scheduler_operation_binding import sources
from tests.ambit.test_slurm_channel_capture_run import _references


BINDER = Path("src/ambit/controller_scheduler_operation_binding.py").resolve()


def source_files(tmp_path: Path) -> tuple[dict[str, Path], tuple[str, ...]]:
    observed, operation, projected, reconciled, digests = sources()
    payloads = {
        "observation": encode_controller_scheduler_operation(observed),
        "operation": encode_canonical_record(operation),
        "projection": encode_pilot_task_process_projection(projected),
        "reconciliation": encode_slurm_reconciliation_result(reconciled),
    }
    now = datetime(2026, 10, 15, tzinfo=timezone.utc)
    payloads["gateway_manifest"] = (
        f"{hashlib.sha256(payloads['observation']).hexdigest()}  observation.json\n"
        f"{hashlib.sha256(payloads['operation']).hexdigest()}  operation.jsonl\n"
    ).encode("ascii")
    references = tuple(
        replace(
            reference,
            source_snapshot_id=source_snapshot_id,
            observation_sha256="f" * 64,
        )
        for reference, source_snapshot_id in zip(
            _references(), reconciled.source_snapshot_ids
        )
    )
    payloads["reconciliation_report"] = encode_slurm_reconciliation_run_report(
        SlurmReconciliationRunReport(
            reconciliation_id="controller-scheduler-binding-r1",
            run_id=reconciled.run_id,
            explicit_step_component="0",
            reconciler_identifier=SLURM_RECONCILER_IDENTIFIER,
            reconciler_version=SLURM_RECONCILER_VERSION,
            started_at_utc=now,
            finished_at_utc=now + timedelta(seconds=1),
            input_references=references,
            reconciliation_result_relative_path="reconciliation.json",
            reconciliation_result_sha256=hashlib.sha256(
                payloads["reconciliation"]
            ).hexdigest(),
            reconciliation_result_size_bytes=len(payloads["reconciliation"]),
            result_disposition=reconciled.disposition,
        )
    )
    paths = {}
    for name, payload in payloads.items():
        path = tmp_path / f"{name}.json"
        path.write_bytes(payload)
        paths[name] = path
    return paths, (
        digests[0],
        digests[1],
        hashlib.sha256(payloads["gateway_manifest"]).hexdigest(),
        digests[2],
        digests[3],
        hashlib.sha256(payloads["reconciliation_report"]).hexdigest(),
    )


def test_package_copies_binds_seals_and_replays_exact_sources(tmp_path: Path) -> None:
    paths, digests = source_files(tmp_path)
    destination = tmp_path / "binding"

    result = materialize_controller_scheduler_operation_binding_package(
        observation=paths["observation"],
        operation=paths["operation"],
        gateway_manifest=paths["gateway_manifest"],
        controller_projection=paths["projection"],
        slurm_reconciliation=paths["reconciliation"],
        slurm_reconciliation_report=paths["reconciliation_report"],
        expected_observation_sha256=digests[0],
        expected_operation_sha256=digests[1],
        expected_gateway_manifest_sha256=digests[2],
        expected_controller_projection_sha256=digests[3],
        expected_slurm_reconciliation_sha256=digests[4],
        expected_slurm_reconciliation_report_sha256=digests[5],
        binder_path=BINDER,
        destination=destination,
    )

    assert result.binding.status.value == "confirmed"
    assert result.operation.correlation_status.value == "confirmed-multi-source"
    assert verify_controller_scheduler_operation_binding_package(
        directory=destination,
        binder_path=BINDER,
    ) == result
    assert (destination / "source" / "observation.json").read_bytes() == (
        paths["observation"].read_bytes()
    )
    assert (destination / "authority-operation-bindings.json").is_file()
    assert (destination / "authority-operation-binding-support.json").is_file()


def test_package_feeds_scheduler_operation_to_canonical_authority_projection(
    tmp_path: Path,
) -> None:
    paths, digests = source_files(tmp_path)
    destination = tmp_path / "binding"
    result = materialize_controller_scheduler_operation_binding_package(
        observation=paths["observation"],
        operation=paths["operation"],
        gateway_manifest=paths["gateway_manifest"],
        controller_projection=paths["projection"],
        slurm_reconciliation=paths["reconciliation"],
        slurm_reconciliation_report=paths["reconciliation_report"],
        expected_observation_sha256=digests[0],
        expected_operation_sha256=digests[1],
        expected_gateway_manifest_sha256=digests[2],
        expected_controller_projection_sha256=digests[3],
        expected_slurm_reconciliation_sha256=digests[4],
        expected_slurm_reconciliation_report_sha256=digests[5],
        binder_path=BINDER,
        destination=destination,
    )
    projected = tmp_path / "scheduler-authority-projection"
    operation_path = destination / "operation.jsonl"
    bindings_path = destination / "authority-operation-bindings.json"
    created = materialize_authority_observation_projection(
        channel="canonical",
        operation_stream=operation_path,
        operation_bindings=bindings_path,
        expected_operation_stream_sha256=hashlib.sha256(
            operation_path.read_bytes()
        ).hexdigest(),
        expected_operation_bindings_sha256=hashlib.sha256(
            bindings_path.read_bytes()
        ).hexdigest(),
        destination=projected,
        contract_task_id="contract-task:controller",
        task_vertex_id=result.binding.controller_task_vertex_id or "missing",
        projector_path=Path(projection_module.__file__).resolve(),
    )

    assert len(created.observations) == 1
    assert created.observations[0].operation == "scheduler.submit"
    assert created.observations[0].task_id == "contract-task:controller"
    assert verify_authority_observation_projection(
        directory=projected,
        projector_path=Path(projection_module.__file__).resolve(),
    ) == created


def test_package_rejects_declared_digest_and_destination_reuse(tmp_path: Path) -> None:
    paths, digests = source_files(tmp_path)
    destination = tmp_path / "binding"
    with pytest.raises(
        ControllerSchedulerOperationBindingPackageError,
        match="observation digest",
    ):
        materialize_controller_scheduler_operation_binding_package(
            observation=paths["observation"],
            operation=paths["operation"],
            gateway_manifest=paths["gateway_manifest"],
            controller_projection=paths["projection"],
            slurm_reconciliation=paths["reconciliation"],
            slurm_reconciliation_report=paths["reconciliation_report"],
            expected_observation_sha256="0" * 64,
            expected_operation_sha256=digests[1],
            expected_gateway_manifest_sha256=digests[2],
            expected_controller_projection_sha256=digests[3],
            expected_slurm_reconciliation_sha256=digests[4],
            expected_slurm_reconciliation_report_sha256=digests[5],
            binder_path=BINDER,
            destination=destination,
        )
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_controller_scheduler_operation_binding_package(
            observation=paths["observation"],
            operation=paths["operation"],
            gateway_manifest=paths["gateway_manifest"],
            controller_projection=paths["projection"],
            slurm_reconciliation=paths["reconciliation"],
            slurm_reconciliation_report=paths["reconciliation_report"],
            expected_observation_sha256=digests[0],
            expected_operation_sha256=digests[1],
            expected_gateway_manifest_sha256=digests[2],
            expected_controller_projection_sha256=digests[3],
            expected_slurm_reconciliation_sha256=digests[4],
            expected_slurm_reconciliation_report_sha256=digests[5],
            binder_path=BINDER,
            destination=destination,
        )


def test_replay_rejects_manifest_consistent_derived_substitution(
    tmp_path: Path,
) -> None:
    paths, digests = source_files(tmp_path)
    destination = tmp_path / "binding"
    materialize_controller_scheduler_operation_binding_package(
        observation=paths["observation"],
        operation=paths["operation"],
        gateway_manifest=paths["gateway_manifest"],
        controller_projection=paths["projection"],
        slurm_reconciliation=paths["reconciliation"],
        slurm_reconciliation_report=paths["reconciliation_report"],
        expected_observation_sha256=digests[0],
        expected_operation_sha256=digests[1],
        expected_gateway_manifest_sha256=digests[2],
        expected_controller_projection_sha256=digests[3],
        expected_slurm_reconciliation_sha256=digests[4],
        expected_slurm_reconciliation_report_sha256=digests[5],
        binder_path=BINDER,
        destination=destination,
    )
    operation = destination / "operation.jsonl"
    operation.write_bytes(
        operation.read_bytes().replace(
            b"slurm-cluster:white-lion", b"slurm-cluster:wrong-lion"
        )
    )
    manifest = destination / "SHA256SUMS"
    lines = []
    for path in sorted(destination.rglob("*")):
        if path.is_file() and path != manifest:
            relative = path.relative_to(destination).as_posix()
            lines.append(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {relative}\n"
            )
    manifest.chmod(0o600)
    manifest.write_text("".join(lines), encoding="ascii")

    with pytest.raises(
        ControllerSchedulerOperationBindingPackageError,
        match="semantic replay",
    ):
        verify_controller_scheduler_operation_binding_package(
            directory=destination,
            binder_path=BINDER,
        )
