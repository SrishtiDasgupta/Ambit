from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.ambit.evidence_package_verifier import verify_evidence_package
from src.ambit.schemas.evidence_verification import VerificationDisposition
from src.ambit.schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    ControllerTermination,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunOutcome,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
)
from src.ambit.storage.json_compatibility_manifest import (
    write_compatibility_manifest,
)
from src.ambit.storage.json_run_artifacts import (
    sha256_file,
    write_evidence_manifest,
    write_run_outcome,
    write_run_plan,
)
from tests.ambit.test_compatibility_manifest import manifest as compatibility


NOW = datetime(2026, 10, 9, 12, 0, tzinfo=timezone.utc)


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _ref(name: str) -> VersionedReference:
    return VersionedReference(name, "0.1")


def materialize_package(root: Path) -> None:
    (root / "input").mkdir(parents=True)
    (root / "raw").mkdir()
    input_payload = b"controlled input\n"
    evidence_payload = b'{"event":"open"}\n'
    report_payload = b'{"validation":"pass"}\n'
    (root / "input" / "task.txt").write_bytes(input_payload)
    (root / "raw" / "events.jsonl").write_bytes(evidence_payload)
    (root / "validation.json").write_bytes(report_payload)

    plan = RunPlan(
        run_id="run-001",
        run_label="verification fixture",
        created_at_utc=NOW,
        task=_ref("task"),
        contract=_ref("contract"),
        result_validator=_ref("validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=_ref("policy"),
        runtime_profile=_ref("runtime"),
        inputs=(FrozenInput("task-input", "input/task.txt", _sha(input_payload)),),
        component_versions=(_ref("component"),),
        experimental_repeat=1,
    )
    evidence = EvidenceManifest(
        run_id="run-001",
        sealed_at_utc=NOW + timedelta(seconds=1),
        artifacts=(
            EvidenceArtifact(
                artifact_id="events",
                source=EvidenceSourceRole.ACTIVE_SENSOR,
                relative_path="raw/events.jsonl",
                collection_status=CollectionStatus.COLLECTED,
                size_bytes=len(evidence_payload),
                sha256=_sha(evidence_payload),
            ),
        ),
        collector_versions=(_ref("collector"),),
    )
    report = EvidenceArtifact(
        artifact_id="validation",
        source=EvidenceSourceRole.VALIDATOR,
        relative_path="validation.json",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=len(report_payload),
        sha256=_sha(report_payload),
    )
    write_run_plan(root / "run-plan.json", plan)
    write_evidence_manifest(root / "evidence-manifest.json", evidence)
    outcome = RunOutcome(
        run_id="run-001",
        created_at_utc=NOW + timedelta(seconds=2),
        controller_termination=ControllerTermination.COMPLETED,
        task_result=TaskResult.PASS,
        trace_quality=TraceQuality.PASS,
        evidence_manifest_sha256=sha256_file(root / "evidence-manifest.json"),
        result_validation_report=report,
        producer_versions=(_ref("runner"),),
    )
    write_run_outcome(root / "run-outcome.json", outcome)
    write_compatibility_manifest(
        root / "compatibility-manifest.json", compatibility("run-001")
    )


def test_verifier_rehashes_complete_package_and_accepts_it(tmp_path: Path) -> None:
    materialize_package(tmp_path)

    result = verify_evidence_package(
        tmp_path,
        verification_id="verification-001",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.disposition is VerificationDisposition.VERIFIED
    assert result.failure_codes == ()
    assert result.verified_input_count == 1
    assert result.verified_evidence_count == 2
    assert result.compatibility_epoch_id.startswith("compatibility-sha256:")
    assert len(result.control_artifacts) == 4


def test_verifier_detects_raw_evidence_tampering(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    (tmp_path / "raw" / "events.jsonl").write_bytes(b"tampered\n")

    result = verify_evidence_package(
        tmp_path,
        verification_id="verification-002",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.disposition is VerificationDisposition.REJECTED
    assert "evidence-size-mismatch" in result.failure_codes
    assert "evidence-digest-mismatch" in result.failure_codes


def test_verifier_detects_frozen_input_tampering(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    (tmp_path / "input" / "task.txt").write_bytes(b"changed input\n")

    result = verify_evidence_package(
        tmp_path,
        verification_id="verification-003",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.disposition is VerificationDisposition.REJECTED
    assert result.failure_codes == ("input-digest-mismatch",)


def test_verifier_detects_outcome_to_manifest_break(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    path = tmp_path / "evidence-manifest.json"
    path.write_bytes(path.read_bytes() + b"\n")

    result = verify_evidence_package(
        tmp_path,
        verification_id="verification-004",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.disposition is VerificationDisposition.REJECTED
    assert result.failure_codes == ("evidence-manifest-digest-mismatch",)


def test_verifier_rejects_symlinked_evidence(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    evidence = tmp_path / "raw" / "events.jsonl"
    target = tmp_path / "raw" / "target.jsonl"
    evidence.rename(target)
    evidence.symlink_to(target)

    result = verify_evidence_package(
        tmp_path,
        verification_id="verification-005",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.disposition is VerificationDisposition.REJECTED
    assert result.failure_codes == ("evidence-not-regular",)
