"""Atomic source-bound G10 binding for production negative acceptance."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_acceptance_package import (
    verify_production_negative_acceptance_package,
)
from .production_negative_acceptance_readiness import (
    adapt_negative_acceptance_to_readiness,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
)
from .storage.json_production_negative_acceptance import (
    encode_negative_acceptance_report,
)


PRODUCTION_NEGATIVE_ACCEPTANCE_READINESS_BINDING_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-readiness-binding/v0.1"
)
PRODUCTION_NEGATIVE_ACCEPTANCE_READINESS_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-readiness-provenance/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ROOT_PAYLOADS = (
    "g10-readiness-binding.json",
    "g10-readiness-provenance.json",
    "negative-acceptance-report.json",
    "source-negative-acceptance-SHA256SUMS",
)


class ProductionNegativeAcceptanceReadinessPackageError(ValueError):
    """Raised when an exact-ten report cannot support a sealed G10 binding."""


@dataclass(frozen=True)
class ProductionNegativeAcceptanceReadinessPackage:
    directory: Path
    artifact: ExperimentReadinessArtifact
    assessment: ExperimentReadinessAssessment


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ProductionNegativeAcceptanceReadinessPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            f"{field} changed while read"
        )
    return payload


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _bound_adapter(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_acceptance_readiness",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "adapter source disagrees with loaded implementation"
        ) from exc


def _binding(
    *,
    source_campaign_id: str,
    compatibility_epoch: str,
    source_manifest_sha256: str,
    artifact: ExperimentReadinessArtifact,
    assessment: ExperimentReadinessAssessment,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_ACCEPTANCE_READINESS_BINDING_SCHEMA_V01
            ),
            "source_campaign_id": source_campaign_id,
            "compatibility_epoch": compatibility_epoch,
            "source_manifest_sha256": source_manifest_sha256,
            "artifact": {
                "artifact_id": artifact.artifact_id,
                "schema_version": artifact.schema_version,
                "sha256": artifact.sha256,
            },
            "assessment": {
                "gate": assessment.gate.value,
                "disposition": assessment.disposition.value,
                "evidence_artifact_ids": list(
                    assessment.evidence_artifact_ids
                ),
                "blocker_codes": list(assessment.blocker_codes),
            },
        }
    )


def _provenance(
    *,
    binding_payload: bytes,
    report_payload: bytes,
    source_manifest_payload: bytes,
    adapter_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_ACCEPTANCE_READINESS_PROVENANCE_SCHEMA_V01
            ),
            "binding_sha256": _sha256(binding_payload),
            "report_sha256": _sha256(report_payload),
            "source_manifest_sha256": _sha256(source_manifest_payload),
            "adapter_sha256": _sha256(adapter_payload),
        }
    )


def _decode_binding(
    payload: bytes,
) -> tuple[str, str, str, ExperimentReadinessArtifact, ExperimentReadinessAssessment]:
    try:
        value = json.loads(payload)
        fields = {
            "schema_version",
            "source_campaign_id",
            "compatibility_epoch",
            "source_manifest_sha256",
            "artifact",
            "assessment",
        }
        if not isinstance(value, dict) or set(value) != fields:
            raise ValueError("binding fields")
        raw_artifact = value["artifact"]
        raw_assessment = value["assessment"]
        if (
            value["schema_version"]
            != PRODUCTION_NEGATIVE_ACCEPTANCE_READINESS_BINDING_SCHEMA_V01
            or not isinstance(raw_artifact, dict)
            or set(raw_artifact) != {"artifact_id", "schema_version", "sha256"}
            or not isinstance(raw_assessment, dict)
            or set(raw_assessment)
            != {
                "gate",
                "disposition",
                "evidence_artifact_ids",
                "blocker_codes",
            }
        ):
            raise ValueError("binding structure")
        artifact = ExperimentReadinessArtifact(
            artifact_id=raw_artifact["artifact_id"],
            schema_version=raw_artifact["schema_version"],
            sha256=raw_artifact["sha256"],
        )
        assessment = ExperimentReadinessAssessment(
            gate=ExperimentReadinessGate(raw_assessment["gate"]),
            disposition=ExperimentReadinessGateDisposition(
                raw_assessment["disposition"]
            ),
            evidence_artifact_ids=tuple(
                raw_assessment["evidence_artifact_ids"]
            ),
            blocker_codes=tuple(raw_assessment["blocker_codes"]),
        )
        result = (
            value["source_campaign_id"],
            value["compatibility_epoch"],
            value["source_manifest_sha256"],
            artifact,
            assessment,
        )
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "G10 readiness binding is invalid"
        ) from exc
    if _binding(
        source_campaign_id=result[0],
        compatibility_epoch=result[1],
        source_manifest_sha256=result[2],
        artifact=result[3],
        assessment=result[4],
    ) != payload:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "G10 readiness binding is noncanonical"
        )
    return result


def _derive(
    *,
    source_package: Path,
    source_manifest_sha256: str,
    expected_compatibility_epoch: str,
    artifact_id: str,
    evaluator_path: Path,
    adapter_path: Path,
) -> tuple[
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    dict[str, bytes],
]:
    if _SHA256.fullmatch(source_manifest_sha256) is None:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "source manifest digest disagrees"
        )
    source = verify_production_negative_acceptance_package(
        directory=Path(source_package), evaluator_path=Path(evaluator_path)
    )
    source_manifest_payload = _regular_bytes(
        source.directory / "SHA256SUMS", "source manifest"
    )
    if _sha256(source_manifest_payload) != source_manifest_sha256:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "source manifest digest disagrees"
        )
    report_payload = _regular_bytes(
        source.directory / "negative-acceptance-report.json",
        "negative acceptance report",
    )
    if report_payload != encode_negative_acceptance_report(source.report):
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "source report bytes disagree"
        )
    adapter_payload = _bound_adapter(
        _regular_bytes(Path(adapter_path), "readiness adapter")
    )
    artifact, assessment = adapt_negative_acceptance_to_readiness(
        report=source.report,
        expected_compatibility_epoch=expected_compatibility_epoch,
        artifact_id=artifact_id,
    )
    binding_payload = _binding(
        source_campaign_id=source.report.campaign_id,
        compatibility_epoch=expected_compatibility_epoch,
        source_manifest_sha256=source_manifest_sha256,
        artifact=artifact,
        assessment=assessment,
    )
    payloads = {
        "negative-acceptance-report.json": report_payload,
        "source-negative-acceptance-SHA256SUMS": source_manifest_payload,
        "g10-readiness-binding.json": binding_payload,
        "g10-readiness-provenance.json": _provenance(
            binding_payload=binding_payload,
            report_payload=report_payload,
            source_manifest_payload=source_manifest_payload,
            adapter_payload=adapter_payload,
        ),
    }
    return artifact, assessment, payloads


def materialize_production_negative_acceptance_readiness_package(
    *,
    source_package: Path,
    source_manifest_sha256: str,
    expected_compatibility_epoch: str,
    artifact_id: str,
    evaluator_path: Path,
    adapter_path: Path,
    destination: Path,
) -> ProductionNegativeAcceptanceReadinessPackage:
    """Publish a manifest-last G10 fragment derived from one exact-ten package."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "destination parent must be a real directory"
        )
    artifact, assessment, payloads = _derive(
        source_package=source_package,
        source_manifest_sha256=source_manifest_sha256,
        expected_compatibility_epoch=expected_compatibility_epoch,
        artifact_id=artifact_id,
        evaluator_path=evaluator_path,
        adapter_path=adapter_path,
    )
    try:
        partial.mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.rename(partial, output)
        descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionNegativeAcceptanceReadinessPackage(
        output, artifact, assessment
    )


def verify_production_negative_acceptance_readiness_package(
    *,
    directory: Path,
    source_package: Path,
    source_manifest_sha256: str,
    expected_compatibility_epoch: str,
    artifact_id: str,
    evaluator_path: Path,
    adapter_path: Path,
) -> ProductionNegativeAcceptanceReadinessPackage:
    """Replay the source campaign and recompute the retained G10 fragment."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "package root must be an absolute real directory"
        )
    if {item.name for item in root.iterdir()} != set(_ROOT_PAYLOADS) | {
        "SHA256SUMS"
    }:
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "package root file set is invalid"
        )
    observed = {name: _regular_bytes(root / name, name) for name in _ROOT_PAYLOADS}
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(observed):
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "package checksum manifest disagrees"
        )
    decoded = _decode_binding(observed["g10-readiness-binding.json"])
    artifact, assessment, expected = _derive(
        source_package=source_package,
        source_manifest_sha256=source_manifest_sha256,
        expected_compatibility_epoch=expected_compatibility_epoch,
        artifact_id=artifact_id,
        evaluator_path=evaluator_path,
        adapter_path=adapter_path,
    )
    if observed != expected or decoded[3:] != (artifact, assessment):
        raise ProductionNegativeAcceptanceReadinessPackageError(
            "G10 readiness package disagrees with exact source and implementation"
        )
    return ProductionNegativeAcceptanceReadinessPackage(
        root, artifact, assessment
    )
