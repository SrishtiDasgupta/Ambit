"""Atomic, source-bound packaging for the production negative campaign."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_acceptance import (
    evaluate_production_negative_acceptance,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptancePlan,
    NegativeAcceptanceReport,
)
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_plan,
    decode_negative_acceptance_report,
    decode_negative_acceptance_results,
    encode_negative_acceptance_plan,
    encode_negative_acceptance_report,
    encode_negative_acceptance_results,
)


PRODUCTION_NEGATIVE_ACCEPTANCE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-package-provenance/v0.1"
)
_ROOT_PAYLOADS = (
    "negative-acceptance-plan.json",
    "negative-acceptance-results.json",
    "negative-acceptance-report.json",
    "negative-acceptance-provenance.json",
)


class ProductionNegativeAcceptancePackageError(ValueError):
    """Raised when a negative campaign package cannot be proven exact."""


@dataclass(frozen=True)
class NegativeAcceptanceEvidenceSource:
    cell: NegativeAcceptanceCell
    path: Path


@dataclass(frozen=True)
class NegativeAcceptanceVerifierSource:
    cell: NegativeAcceptanceCell
    path: Path


@dataclass(frozen=True)
class ProductionNegativeAcceptancePackage:
    directory: Path
    report: NegativeAcceptanceReport


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_evaluator(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_acceptance",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeAcceptancePackageError(
            "evaluator source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionNegativeAcceptancePackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ProductionNegativeAcceptancePackageError(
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
        raise ProductionNegativeAcceptancePackageError(f"{field} changed while read")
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


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _evidence_payloads(
    results: tuple[NegativeAcceptanceCellResult, ...],
    sources: tuple[NegativeAcceptanceEvidenceSource, ...],
) -> dict[str, bytes]:
    if not isinstance(sources, tuple) or any(
        not isinstance(item, NegativeAcceptanceEvidenceSource) for item in sources
    ):
        raise ProductionNegativeAcceptancePackageError(
            "evidence sources are invalid"
        )
    by_cell = {item.cell: item.path for item in sources}
    expected = tuple(item.cell for item in results)
    if len(by_cell) != len(sources) or tuple(by_cell) != expected:
        raise ProductionNegativeAcceptancePackageError(
            "evidence sources must exactly match the frozen result cells"
        )
    payloads: dict[str, bytes] = {}
    for result in results:
        payload = _regular_bytes(by_cell[result.cell], result.cell.value)
        if _sha256(payload) != result.evidence_sha256:
            raise ProductionNegativeAcceptancePackageError(
                f"evidence digest disagrees for {result.cell.value}"
            )
        payloads[f"evidence/{result.cell.value}.evidence"] = payload
    return payloads


def _verifier_payloads(
    results: tuple[NegativeAcceptanceCellResult, ...],
    sources: tuple[NegativeAcceptanceVerifierSource, ...],
) -> dict[str, bytes]:
    if not isinstance(sources, tuple) or any(
        not isinstance(item, NegativeAcceptanceVerifierSource) for item in sources
    ):
        raise ProductionNegativeAcceptancePackageError(
            "verifier sources are invalid"
        )
    by_cell = {item.cell: item.path for item in sources}
    expected = tuple(item.cell for item in results)
    if len(by_cell) != len(sources) or tuple(by_cell) != expected:
        raise ProductionNegativeAcceptancePackageError(
            "verifier sources must exactly match the frozen result cells"
        )
    payloads: dict[str, bytes] = {}
    for result in results:
        payload = _regular_bytes(by_cell[result.cell], result.cell.value)
        if _sha256(payload) != result.verifier_sha256:
            raise ProductionNegativeAcceptancePackageError(
                f"verifier digest disagrees for {result.cell.value}"
            )
        payloads[f"verifiers/{result.cell.value}.py"] = payload
    return payloads


def _provenance(
    *,
    plan: NegativeAcceptancePlan,
    plan_payload: bytes,
    results_payload: bytes,
    report_payload: bytes,
    evaluator_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_ACCEPTANCE_PROVENANCE_SCHEMA_V01
            ),
            "campaign_id": plan.campaign_id,
            "compatibility_epoch": plan.compatibility_epoch,
            "plan_sha256": _sha256(plan_payload),
            "results_sha256": _sha256(results_payload),
            "report_sha256": _sha256(report_payload),
            "evaluator_sha256": _sha256(evaluator_payload),
            "result_count": len(tuple(NegativeAcceptanceCell)),
        }
    )


def materialize_production_negative_acceptance_package(
    *,
    plan: NegativeAcceptancePlan,
    results: tuple[NegativeAcceptanceCellResult, ...],
    evidence_sources: tuple[NegativeAcceptanceEvidenceSource, ...],
    verifier_sources: tuple[NegativeAcceptanceVerifierSource, ...],
    evaluator_path: Path,
    destination: Path,
) -> ProductionNegativeAcceptancePackage:
    """Publish a manifest-last package after replaying all ten cells."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativeAcceptancePackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativeAcceptancePackageError(
            "destination parent must be a real directory"
        )
    evaluator_payload = _bound_evaluator(
        _regular_bytes(Path(evaluator_path), "evaluator")
    )
    plan_payload = encode_negative_acceptance_plan(plan)
    results_payload = encode_negative_acceptance_results(results)
    report = evaluate_production_negative_acceptance(
        plan=plan,
        plan_sha256=_sha256(plan_payload),
        results=results,
    )
    report_payload = encode_negative_acceptance_report(report)
    payloads = {
        "negative-acceptance-plan.json": plan_payload,
        "negative-acceptance-results.json": results_payload,
        "negative-acceptance-report.json": report_payload,
        "negative-acceptance-provenance.json": _provenance(
            plan=plan,
            plan_payload=plan_payload,
            results_payload=results_payload,
            report_payload=report_payload,
            evaluator_payload=evaluator_payload,
        ),
        **_evidence_payloads(results, evidence_sources),
        **_verifier_payloads(results, verifier_sources),
    }
    try:
        partial.mkdir(mode=0o700)
        (partial / "evidence").mkdir(mode=0o700)
        (partial / "verifiers").mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        evidence_descriptor = os.open(
            partial / "evidence", os.O_RDONLY | os.O_DIRECTORY
        )
        try:
            os.fsync(evidence_descriptor)
        finally:
            os.close(evidence_descriptor)
        verifier_descriptor = os.open(
            partial / "verifiers", os.O_RDONLY | os.O_DIRECTORY
        )
        try:
            os.fsync(verifier_descriptor)
        finally:
            os.close(verifier_descriptor)
        partial_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(partial_descriptor)
        finally:
            os.close(partial_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionNegativeAcceptancePackage(output, report)


def verify_production_negative_acceptance_package(
    *,
    directory: Path,
    evaluator_path: Path,
) -> ProductionNegativeAcceptancePackage:
    """Re-hash evidence and recompute the campaign report."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionNegativeAcceptancePackageError(
            "package root must be an absolute real directory"
        )
    expected_root = set(_ROOT_PAYLOADS) | {
        "SHA256SUMS",
        "evidence",
        "verifiers",
    }
    if {item.name for item in root.iterdir()} != expected_root:
        raise ProductionNegativeAcceptancePackageError(
            "package root file set is invalid"
        )
    evidence_root = root / "evidence"
    if evidence_root.is_symlink() or not evidence_root.is_dir():
        raise ProductionNegativeAcceptancePackageError(
            "evidence root is invalid"
        )
    verifier_root = root / "verifiers"
    if verifier_root.is_symlink() or not verifier_root.is_dir():
        raise ProductionNegativeAcceptancePackageError(
            "verifier root is invalid"
        )
    payloads = {name: _regular_bytes(root / name, name) for name in _ROOT_PAYLOADS}
    try:
        plan = decode_negative_acceptance_plan(
            payloads["negative-acceptance-plan.json"]
        )
        results = decode_negative_acceptance_results(
            payloads["negative-acceptance-results.json"]
        )
        observed_report = decode_negative_acceptance_report(
            payloads["negative-acceptance-report.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeAcceptancePackageError(
            "negative-acceptance control artifact is invalid"
        ) from exc
    expected_evidence = {
        f"{item.cell.value}.evidence" for item in results
    }
    if {item.name for item in evidence_root.iterdir()} != expected_evidence:
        raise ProductionNegativeAcceptancePackageError(
            "evidence file set is invalid"
        )
    expected_verifiers = {f"{item.cell.value}.py" for item in results}
    if {item.name for item in verifier_root.iterdir()} != expected_verifiers:
        raise ProductionNegativeAcceptancePackageError(
            "verifier file set is invalid"
        )
    for result in results:
        name = f"evidence/{result.cell.value}.evidence"
        payloads[name] = _regular_bytes(root / name, result.cell.value)
        if _sha256(payloads[name]) != result.evidence_sha256:
            raise ProductionNegativeAcceptancePackageError(
                f"preserved evidence digest disagrees for {result.cell.value}"
            )
        verifier_name = f"verifiers/{result.cell.value}.py"
        payloads[verifier_name] = _regular_bytes(
            root / verifier_name,
            f"{result.cell.value} verifier",
        )
        if _sha256(payloads[verifier_name]) != result.verifier_sha256:
            raise ProductionNegativeAcceptancePackageError(
                f"preserved verifier digest disagrees for {result.cell.value}"
            )
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise ProductionNegativeAcceptancePackageError(
            "package checksum manifest disagrees"
        )
    evaluator_payload = _bound_evaluator(
        _regular_bytes(Path(evaluator_path), "evaluator")
    )
    plan_payload = payloads["negative-acceptance-plan.json"]
    expected_report = evaluate_production_negative_acceptance(
        plan=plan,
        plan_sha256=_sha256(plan_payload),
        results=results,
    )
    expected_report_payload = encode_negative_acceptance_report(expected_report)
    expected_provenance = _provenance(
        plan=plan,
        plan_payload=plan_payload,
        results_payload=payloads["negative-acceptance-results.json"],
        report_payload=expected_report_payload,
        evaluator_payload=evaluator_payload,
    )
    if (
        observed_report != expected_report
        or payloads["negative-acceptance-report.json"] != expected_report_payload
        or payloads["negative-acceptance-provenance.json"]
        != expected_provenance
    ):
        raise ProductionNegativeAcceptancePackageError(
            "campaign report or provenance disagrees with exact inputs"
        )
    return ProductionNegativeAcceptancePackage(root, expected_report)
