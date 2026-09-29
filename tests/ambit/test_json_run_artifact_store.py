from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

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
from src.ambit.storage.json_run_artifacts import (
    ArtifactAlreadyExistsError,
    ArtifactDecodeError,
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
    sha256_file,
    write_evidence_manifest,
    write_run_outcome,
    write_run_plan,
)


SHA_A = "a" * 64
SHA_B = "b" * 64
UTC_TIME = datetime(2026, 9, 29, 10, 0, tzinfo=timezone.utc)


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier=identifier, version="0.1")


def plan() -> RunPlan:
    return RunPlan(
        run_id="run-1",
        run_label="pilot-csv-summary_direct_repeat-001",
        created_at_utc=UTC_TIME,
        task=ref("pilot-csv-summary"),
        contract=ref("pilot-contract"),
        result_validator=ref("pilot-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("direct-controller"),
        runtime_profile=ref("apptainer-default"),
        inputs=(FrozenInput("task_input", "input/input.csv", SHA_A),),
        # Deliberately unsorted: deterministic encoding must not depend on
        # construction order for set-like collections.
        component_versions=(ref("state-reconstructor"), ref("canonical-records")),
        experimental_repeat=1,
    )


def evidence() -> EvidenceManifest:
    first = EvidenceArtifact(
        artifact_id="z-slurm",
        source=EvidenceSourceRole.SCHEDULER,
        relative_path="raw/slurm.jsonl",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=22,
        sha256=SHA_B,
    )
    second = EvidenceArtifact(
        artifact_id="a-controller",
        source=EvidenceSourceRole.CONTROLLER_JOURNAL,
        relative_path="raw/controller.jsonl",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=11,
        sha256=SHA_A,
    )
    return EvidenceManifest(
        run_id="run-1",
        sealed_at_utc=UTC_TIME,
        artifacts=(first, second),
        collector_versions=(ref("slurm-collector"), ref("controller-collector")),
    )


def outcome() -> RunOutcome:
    report = EvidenceArtifact(
        artifact_id="validation-report",
        source=EvidenceSourceRole.VALIDATOR,
        relative_path="derived/result-validation.json",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=33,
        sha256=SHA_A,
    )
    return RunOutcome(
        run_id="run-1",
        created_at_utc=UTC_TIME,
        controller_termination=ControllerTermination.COMPLETED,
        task_result=TaskResult.PASS,
        trace_quality=TraceQuality.PASS,
        evidence_manifest_sha256=SHA_B,
        result_validation_report=report,
        producer_versions=(ref("trace-quality"), ref("result-validator")),
    )


def test_run_plan_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"
    expected = plan()

    write_run_plan(path, expected)

    assert read_run_plan(path) == expected


def test_evidence_manifest_round_trip_uses_canonical_collection_order(
    tmp_path: Path,
) -> None:
    path = tmp_path / "evidence-manifest.json"

    write_evidence_manifest(path, evidence())
    decoded = json.loads(path.read_text(encoding="utf-8"))

    assert [item["artifact_id"] for item in decoded["artifacts"]] == [
        "a-controller",
        "z-slurm",
    ]
    assert read_evidence_manifest(path).artifacts == tuple(
        sorted(evidence().artifacts, key=lambda item: item.artifact_id)
    )
    assert decoded["artifacts"][0]["source"] == "controller-journal"
    assert decoded["artifacts"][1]["source"] == "scheduler"


def test_run_outcome_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "run-outcome.json"
    expected = outcome()

    write_run_outcome(path, expected)

    assert read_run_outcome(path) == expected


def test_same_plan_has_identical_bytes(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    write_run_plan(first, plan())
    write_run_plan(second, plan())

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes().endswith(b"\n")


def test_timestamp_is_canonical_utc(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"

    write_run_plan(path, plan())

    decoded = json.loads(path.read_text(encoding="utf-8"))
    assert decoded["created_at_utc"] == "2026-09-29T10:00:00Z"


def test_write_does_not_overwrite_existing_artifact(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"
    path.write_text("original", encoding="utf-8")

    with pytest.raises(ArtifactAlreadyExistsError):
        write_run_plan(path, plan())

    assert path.read_text(encoding="utf-8") == "original"


def test_write_requires_existing_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "not-created" / "run-plan.json"

    with pytest.raises(FileNotFoundError):
        write_run_plan(path, plan())

    assert not path.parent.exists()


def test_reader_rejects_unknown_fields(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"
    write_run_plan(path, plan())
    decoded = json.loads(path.read_text(encoding="utf-8"))
    decoded["unexpected"] = "must not be ignored"
    path.write_text(json.dumps(decoded), encoding="utf-8")

    with pytest.raises(ArtifactDecodeError, match="unexpected fields"):
        read_run_plan(path)


def test_reader_rejects_wrong_document_kind(tmp_path: Path) -> None:
    path = tmp_path / "artifact.json"
    write_evidence_manifest(path, evidence())

    with pytest.raises(ArtifactDecodeError, match="schema_version"):
        read_run_plan(path)


def test_reader_wraps_malformed_json(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(ArtifactDecodeError, match="invalid JSON"):
        read_run_plan(path)


def test_file_checksum_matches_written_bytes(tmp_path: Path) -> None:
    path = tmp_path / "run-plan.json"
    write_run_plan(path, plan())

    import hashlib

    assert sha256_file(path) == hashlib.sha256(path.read_bytes()).hexdigest()
