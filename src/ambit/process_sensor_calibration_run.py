"""Portable assembly of one immutable process-sensor calibration run.

The executor is injected. This module owns artifact ordering, validation, sealing,
and run-directory publication, but contains no privileged Linux behavior.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Callable

from src.ambit.schemas.process_sensor_calibration import (
    CalibrationProvenance,
    CalibrationTraceDisposition,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    ControllerTermination,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    RunOutcome,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
    validate_run_artifact_set,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    write_calibration_cell,
    write_calibration_provenance,
    write_calibration_result,
)
from src.ambit.storage.json_run_artifacts import (
    sha256_file,
    write_evidence_manifest,
    write_run_outcome,
    write_run_plan,
)


class CalibrationRunAssemblyError(ValueError):
    """Raised when a run cannot be safely assembled or sealed."""


@dataclass(frozen=True)
class CalibrationExecutionContext:
    """Precreated paths and frozen records supplied to an executor."""

    run_directory: Path
    process_stream_path: Path
    workload_record_path: Path
    collector_stderr_path: Path
    workload_stderr_path: Path
    plan: RunPlan
    cell: ProcessSensorCalibrationCell


@dataclass(frozen=True)
class CalibrationExecutionOutput:
    """Structured values returned after an executor stops measured work."""

    provenance: CalibrationProvenance
    validation_result: ProcessSensorCalibrationResult
    collector_versions: tuple[VersionedReference, ...]
    producer_versions: tuple[VersionedReference, ...]


CalibrationExecutor = Callable[
    [CalibrationExecutionContext], CalibrationExecutionOutput
]
Clock = Callable[[], datetime]


def _simple_name(value: str) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in (".", "..")
        and "/" not in value
        and "\x00" not in value
    )


def _validate_plan_cell(plan: RunPlan, cell: ProcessSensorCalibrationCell) -> str:
    if not _simple_name(plan.run_id):
        raise CalibrationRunAssemblyError("run_id must be a simple directory name")
    if plan.controller_kind is not ControllerKind.DETERMINISTIC:
        raise CalibrationRunAssemblyError(
            "calibration run plan must use a deterministic controller"
        )
    if len(plan.inputs) != 1:
        raise CalibrationRunAssemblyError(
            "portable calibration assembler supports only the calibration_cell input"
        )
    matching = tuple(
        item
        for item in plan.inputs
        if item.logical_name == "calibration_cell"
    )
    if len(matching) != 1:
        raise CalibrationRunAssemblyError(
            "run plan must contain exactly one calibration_cell input"
        )
    frozen = matching[0]
    if frozen.relative_path != "input/calibration-cell.json":
        raise CalibrationRunAssemblyError(
            "calibration_cell input must use input/calibration-cell.json"
        )
    digest = calibration_cell_sha256(cell)
    if frozen.sha256 != digest:
        raise CalibrationRunAssemblyError(
            "run plan calibration_cell digest does not match the supplied cell"
        )
    return digest


def _validate_private_file(path: Path, *, allow_empty: bool) -> None:
    if path.is_symlink() or not path.is_file():
        raise CalibrationRunAssemblyError(
            f"raw artifact must be a regular file: {path.name}"
        )
    metadata = path.stat()
    if metadata.st_size == 0 and not allow_empty:
        raise CalibrationRunAssemblyError(
            f"raw artifact must be nonempty: {path.name}"
        )
    if stat.S_IMODE(metadata.st_mode) & 0o077:
        raise CalibrationRunAssemblyError(
            f"raw artifact must be private mode 0600: {path.name}"
        )


def _artifact(
    run_directory: Path,
    *,
    artifact_id: str,
    source: EvidenceSourceRole,
    relative_path: str,
) -> EvidenceArtifact:
    path = run_directory / relative_path
    return EvidenceArtifact(
        artifact_id=artifact_id,
        source=source,
        relative_path=relative_path,
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
    )


def _validate_execution_output(
    plan: RunPlan,
    cell: ProcessSensorCalibrationCell,
    cell_digest: str,
    output: CalibrationExecutionOutput,
) -> None:
    if not isinstance(output, CalibrationExecutionOutput):
        raise CalibrationRunAssemblyError(
            "executor must return CalibrationExecutionOutput"
        )
    if output.provenance.run_id != plan.run_id:
        raise CalibrationRunAssemblyError("provenance run_id does not match plan")
    if output.validation_result.run_id != plan.run_id:
        raise CalibrationRunAssemblyError(
            "validation result run_id does not match plan"
        )
    if output.validation_result.calibration_cell_sha256 != cell_digest:
        raise CalibrationRunAssemblyError(
            "validation result calibration-cell digest does not match plan"
        )
    if output.provenance.requested_workload_cpu != cell.workload_cpu:
        raise CalibrationRunAssemblyError(
            "provenance workload CPU does not match calibration cell"
        )
    if output.provenance.requested_collector_cpu != cell.collector_cpu:
        raise CalibrationRunAssemblyError(
            "provenance collector CPU does not match calibration cell"
        )
    target_path = PurePosixPath(output.provenance.target_cgroup_path)
    workload_path = PurePosixPath(output.provenance.workload_cgroup_path)
    if cell.scope_match is ProcessSensorScopeMatch.EXACT:
        if (
            workload_path != target_path
            or output.provenance.workload_cgroup_id
            != output.provenance.target_cgroup_id
        ):
            raise CalibrationRunAssemblyError(
                "exact scope requires the target and workload cgroup to match"
            )
    else:
        target_parts = target_path.parts
        if (
            workload_path == target_path
            or workload_path.parts[: len(target_parts)] != target_parts
            or output.provenance.workload_cgroup_id
            == output.provenance.target_cgroup_id
        ):
            raise CalibrationRunAssemblyError(
                "descendant scope requires a distinct workload cgroup beneath the target"
            )
    if (
        output.validation_result.trace_disposition
        is CalibrationTraceDisposition.CLEAN
        and output.validation_result.observed_events != cell.expected_events
    ):
        raise CalibrationRunAssemblyError(
            "clean validation result does not match expected event counts"
        )
    if not output.collector_versions:
        raise CalibrationRunAssemblyError("collector_versions cannot be empty")
    if not output.producer_versions:
        raise CalibrationRunAssemblyError("producer_versions cannot be empty")


def execute_calibration_run(
    *,
    root: Path,
    plan: RunPlan,
    cell: ProcessSensorCalibrationCell,
    executor: CalibrationExecutor,
    clock: Clock,
) -> Path:
    """Execute through an injected boundary and publish one sealed run directory."""

    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    cell_digest = _validate_plan_cell(plan, cell)
    partial = root_path / f"{plan.run_id}.partial"
    final = root_path / plan.run_id
    if partial.exists() or final.exists():
        raise CalibrationRunAssemblyError(
            f"run directory already exists for {plan.run_id}"
        )

    partial.mkdir(mode=0o700)
    (partial / "input").mkdir(mode=0o700)
    (partial / "raw").mkdir(mode=0o700)
    (partial / "derived").mkdir(mode=0o700)
    write_calibration_cell(partial / "input/calibration-cell.json", cell)
    write_run_plan(partial / "run-plan.json", plan)

    context = CalibrationExecutionContext(
        run_directory=partial,
        process_stream_path=partial / "raw/process.jsonl",
        workload_record_path=partial / "raw/workload.json",
        collector_stderr_path=partial / "raw/collector.stderr",
        workload_stderr_path=partial / "raw/workload.stderr",
        plan=plan,
        cell=cell,
    )
    output = executor(context)
    _validate_execution_output(plan, cell, cell_digest, output)
    _validate_private_file(context.process_stream_path, allow_empty=False)
    _validate_private_file(context.workload_record_path, allow_empty=False)
    _validate_private_file(context.collector_stderr_path, allow_empty=True)
    _validate_private_file(context.workload_stderr_path, allow_empty=True)

    provenance_path = partial / "raw/provenance.json"
    result_path = partial / "derived/calibration-validation.json"
    write_calibration_provenance(provenance_path, output.provenance)
    write_calibration_result(result_path, output.validation_result)

    sealed_at = clock()
    manifest = EvidenceManifest(
        run_id=plan.run_id,
        sealed_at_utc=sealed_at,
        artifacts=(
            _artifact(
                partial,
                artifact_id="process-collector-stderr",
                source=EvidenceSourceRole.ACTIVE_SENSOR,
                relative_path="raw/collector.stderr",
            ),
            _artifact(
                partial,
                artifact_id="process-lifecycle-stream",
                source=EvidenceSourceRole.ACTIVE_SENSOR,
                relative_path="raw/process.jsonl",
            ),
            _artifact(
                partial,
                artifact_id="calibration-provenance",
                source=EvidenceSourceRole.EXPERIMENT_HARNESS,
                relative_path="raw/provenance.json",
            ),
            _artifact(
                partial,
                artifact_id="stress-workload-record",
                source=EvidenceSourceRole.CONTROLLER_JOURNAL,
                relative_path="raw/workload.json",
            ),
            _artifact(
                partial,
                artifact_id="stress-workload-stderr",
                source=EvidenceSourceRole.CONTROLLER_JOURNAL,
                relative_path="raw/workload.stderr",
            ),
        ),
        collector_versions=output.collector_versions,
    )
    manifest_path = partial / "evidence-manifest.json"
    write_evidence_manifest(manifest_path, manifest)

    validation_artifact = _artifact(
        partial,
        artifact_id="calibration-validation-report",
        source=EvidenceSourceRole.VALIDATOR,
        relative_path="derived/calibration-validation.json",
    )
    clean = (
        output.validation_result.trace_disposition
        is CalibrationTraceDisposition.CLEAN
    )
    outcome = RunOutcome(
        run_id=plan.run_id,
        created_at_utc=clock(),
        controller_termination=(
            ControllerTermination.COMPLETED
            if output.validation_result.workload_completed
            else ControllerTermination.FAILED
        ),
        task_result=TaskResult.PASS if clean else TaskResult.FAIL,
        trace_quality=TraceQuality.PASS if clean else TraceQuality.FAIL,
        evidence_manifest_sha256=sha256_file(manifest_path),
        result_validation_report=validation_artifact,
        producer_versions=output.producer_versions,
    )
    write_run_outcome(partial / "run-outcome.json", outcome)
    validate_run_artifact_set(plan, manifest, outcome)

    if final.exists():
        raise CalibrationRunAssemblyError(
            f"final run directory already exists for {plan.run_id}"
        )
    os.rename(partial, final)
    return final
