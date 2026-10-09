from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.evidence_package_verifier import verify_evidence_package
from src.ambit.pilot_generic_package import (
    PilotGenericPackageError,
    assemble_pilot_generic_package,
)
from src.ambit.run_recovery import inspect_run_recovery
from src.ambit.schemas.evidence_verification import VerificationDisposition
from src.ambit.schemas.run_recovery import RecoveryAction, RecoveryPhase
from src.ambit.schemas.run_artifacts import TaskResult, TraceQuality
from src.ambit.storage.json_compatibility_manifest import (
    write_compatibility_manifest,
)
from src.ambit.storage.json_run_artifacts import (
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
)
from tests.ambit.test_compatibility_manifest import manifest as compatibility
from tests.ambit.test_pilot_process_scope_loader import (
    RUN_ID,
    canonical,
    write_bound_journal,
)
from tests.ambit.pilot_complete_source_fixture import complete_sealed_tree


NOW = datetime(2026, 10, 9, 14, 0, tzinfo=timezone.utc)


def _compatibility(tmp_path: Path, run_id: str = RUN_ID) -> Path:
    path = tmp_path / "compatibility-source.json"
    write_compatibility_manifest(path, compatibility(run_id))
    return path


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _destination(tmp_path: Path) -> Path:
    parent = tmp_path / "generic"
    parent.mkdir()
    return parent / RUN_ID


def test_assembly_preserves_pilot_bytes_and_builds_verifiable_generic_package(
    tmp_path: Path,
) -> None:
    source = complete_sealed_tree(tmp_path / "source", with_parents=True)
    source_outcome = (source / "run-outcome.json").read_bytes()
    destination = _destination(tmp_path)

    result = assemble_pilot_generic_package(
        source,
        _compatibility(tmp_path),
        destination,
        assembled_at_utc=NOW,
    )

    assert result.package_root == destination
    assert result.source_file_count > 0
    assert (destination / "source/pilot/run-outcome.json").read_bytes() == source_outcome
    assert (source / "run-outcome.json").read_bytes() == source_outcome
    plan = read_run_plan(destination / "run-plan.json")
    manifest = read_evidence_manifest(destination / "evidence-manifest.json")
    outcome = read_run_outcome(destination / "run-outcome.json")
    assert plan.run_id == manifest.run_id == outcome.run_id == RUN_ID
    assert outcome.task_result is TaskResult.PASS
    assert outcome.trace_quality is TraceQuality.QUALIFIED
    assert outcome.result_validation_report is not None
    assert outcome.result_validation_report.relative_path == (
        "derived/pilot-source-validation.json"
    )
    validation = json.loads(
        (destination / "derived/pilot-source-validation.json").read_bytes()
    )
    assert validation["schema_version"] == "ambit.pilot-source-validation/v0.2"
    assert validation["journal_validation"] == "verified-complete-outcome-bound"
    assert validation["workload_completion_validation"] == (
        "verified-reproduced-outcome-bound"
    )
    assert any(
        item.relative_path == "source/pilot/run-outcome.json"
        for item in manifest.artifacts
    )
    source_paths = {
        path.relative_to(source).as_posix()
        for path in source.rglob("*")
        if path.is_file()
    }
    copied_paths = {
        path.relative_to(destination / "source/pilot").as_posix()
        for path in (destination / "source/pilot").rglob("*")
        if path.is_file()
    }
    assert copied_paths == source_paths
    assert len(manifest.artifacts) == len(source_paths)
    verification = verify_evidence_package(
        destination,
        verification_id="pilot-adapter-test",
        verified_at_utc=NOW,
    )
    assert verification.disposition is VerificationDisposition.VERIFIED
    assert verification.failure_codes == ()
    recovery = inspect_run_recovery(destination)
    assert recovery.phase is RecoveryPhase.OUTCOME_SEALED
    assert recovery.next_action is RecoveryAction.VERIFY


def test_assembly_rejects_changed_source_without_publishing(tmp_path: Path) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    member = source / "collector-terminal/process.jsonl"
    member.write_bytes(member.read_bytes() + b"changed\n")
    destination = _destination(tmp_path)

    with pytest.raises(PilotGenericPackageError, match="pilot evidence"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path),
            destination,
            assembled_at_utc=NOW,
        )

    assert not destination.exists()


@pytest.mark.parametrize("mutation", ("missing", "changed"))
def test_assembly_requires_a_complete_outcome_bound_journal(
    tmp_path: Path, mutation: str
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    journal = source / "journal"
    if mutation == "missing":
        for path in journal.iterdir():
            path.unlink()
        journal.rmdir()
    else:
        completed = next(journal.glob("*-completed.json"))
        completed.write_bytes(completed.read_bytes() + b" ")

    with pytest.raises(PilotGenericPackageError, match="journal"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path),
            _destination(tmp_path),
            assembled_at_utc=NOW,
        )


@pytest.mark.parametrize("mutation", ("member", "plan"))
def test_assembly_requires_reproducible_outcome_bound_workload_completion(
    tmp_path: Path, mutation: str
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    if mutation == "member":
        member = source / "workload-completion/task-output.json"
        member.chmod(0o600)
        member.write_bytes(member.read_bytes() + b" ")
    else:
        plan_path = source / "preflight/deployment-plan.json"
        plan_path.write_bytes(plan_path.read_bytes() + b" ")

    with pytest.raises(PilotGenericPackageError, match="workload-completion"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path),
            _destination(tmp_path),
            assembled_at_utc=NOW,
        )


@pytest.mark.parametrize("unsafe_kind", ["symlink", "partial"])
def test_assembly_rejects_unaccounted_unsafe_source_entries(
    tmp_path: Path, unsafe_kind: str
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    if unsafe_kind == "symlink":
        (source / "unexpected-link").symlink_to(source / "run-outcome.json")
    else:
        (source / ".retained.partial").write_bytes(b"interrupted")
    destination = _destination(tmp_path)

    with pytest.raises(PilotGenericPackageError, match="source tree"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path),
            destination,
            assembled_at_utc=NOW,
        )

    assert not destination.exists()


def test_assembly_rejects_compatibility_for_another_run(tmp_path: Path) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    destination = _destination(tmp_path)

    with pytest.raises(PilotGenericPackageError, match="run_id"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path, "another-run"),
            destination,
            assembled_at_utc=NOW,
        )

    assert not destination.exists()


def test_assembly_is_write_once(tmp_path: Path) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    destination = _destination(tmp_path)
    compatibility_path = _compatibility(tmp_path)
    assemble_pilot_generic_package(
        source, compatibility_path, destination, assembled_at_utc=NOW
    )

    with pytest.raises(PilotGenericPackageError, match="already exists"):
        assemble_pilot_generic_package(
            source, compatibility_path, destination, assembled_at_utc=NOW
        )


def test_v02_source_requires_and_verifies_bound_invocation_manifest(
    tmp_path: Path,
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    invocation = source / "apptainer-invocation-000001"
    invocation.mkdir()
    member = invocation / "qualification.json"
    member.write_bytes(canonical({"qualified": True}))
    invocation_manifest = {
        "evidence_schema_version": (
            "ambit.pilot-harness-invocation-evidence/v0.1"
        ),
        "files": [
            {
                "path": "qualification.json",
                "sha256": _sha(member.read_bytes()),
                "size_bytes": member.stat().st_size,
            }
        ],
        "invocation_identity": "apptainer-invocation-sha256:" + "a" * 64,
        "invocation_ordinal": 1,
        "invocation_plan_sha256": "b" * 64,
        "qualification_disposition": "qualified",
        "run_id": RUN_ID,
        "schema_version": "ambit.pilot-harness-invocation-manifest/v0.1",
    }
    manifest_path = invocation / "manifest.json"
    manifest_path.write_bytes(canonical(invocation_manifest))
    outcome_path = source / "run-outcome.json"
    outcome = json.loads(outcome_path.read_bytes())
    outcome["schema_version"] = "ambit.pilot-harness-outcome/v0.2"
    outcome["invocation_evidence_sha256"] = _sha(manifest_path.read_bytes())
    outcome_path.write_bytes(canonical(outcome))
    write_bound_journal(source)

    destination = _destination(tmp_path)
    result = assemble_pilot_generic_package(
        source,
        _compatibility(tmp_path),
        destination,
        assembled_at_utc=NOW,
    )

    report = json.loads(
        (destination / "derived/pilot-source-validation.json").read_bytes()
    )
    assert result.invocation_validation == "verified-qualified"
    assert report["invocation_validation"] == "verified-qualified"
    assert report["source_outcome_schema"] == "ambit.pilot-harness-outcome/v0.2"


def test_v02_source_rejects_changed_invocation_member(tmp_path: Path) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    outcome_path = source / "run-outcome.json"
    outcome = json.loads(outcome_path.read_bytes())
    outcome["schema_version"] = "ambit.pilot-harness-outcome/v0.2"
    outcome["invocation_evidence_sha256"] = "a" * 64
    outcome_path.write_bytes(canonical(outcome))
    write_bound_journal(source)

    with pytest.raises(PilotGenericPackageError, match="invocation"):
        assemble_pilot_generic_package(
            source,
            _compatibility(tmp_path),
            _destination(tmp_path),
            assembled_at_utc=NOW,
        )
