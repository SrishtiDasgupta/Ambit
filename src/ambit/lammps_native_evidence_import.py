"""Named qualification adapter over the shared native step transfer codec."""

from __future__ import annotations

from pathlib import Path

from .production_native_step_import import (
    GENERIC_SCHEMA,
    NativeStepImportError as LammpsNativeEvidenceImportError,
    _verify_native_evidence_import,
    create_native_step_import,
)


def create_lammps_native_evidence_import(
    *, destination: Path, source_root: Path, run_id: str, job_id: int,
    step_number: int, expected_node_manifests: tuple[tuple[str, str], ...],
    compatibility_manifest: Path, expected_compatibility_sha256: str,
    run_plan: Path | None = None, run_binding: Path | None = None,
    task_authority_contract: Path | None = None,
    expected_task_authority_contract_sha256: str | None = None,
    trusted_uid: int = 0,
) -> dict[str, object]:
    """Keep the named qualification's contract and serialized schema explicit."""
    return create_native_step_import(
        destination=destination, source_root=source_root, run_id=run_id,
        job_id=job_id, step_number=step_number,
        expected_node_manifests=expected_node_manifests,
        compatibility_manifest=compatibility_manifest,
        expected_compatibility_sha256=expected_compatibility_sha256,
        run_plan=run_plan, run_binding=run_binding,
        task_authority_contract=task_authority_contract,
        expected_task_authority_contract_sha256=expected_task_authority_contract_sha256,
        trusted_uid=trusted_uid, _generic_import=False,
        _required_task_id="task:lammps-lj-recovery:v2",
    )


def verify_lammps_native_evidence_import(directory: Path) -> dict[str, object]:
    """Replay the named qualification without admitting the generic schema."""
    result = _verify_native_evidence_import(directory)
    if result.get("schema_version") == GENERIC_SCHEMA:
        raise LammpsNativeEvidenceImportError("named qualification import schema is required")
    return result
