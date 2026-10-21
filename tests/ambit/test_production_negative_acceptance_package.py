from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

import src.ambit.production_negative_acceptance as evaluator_module

from src.ambit.production_negative_acceptance_package import (
    NegativeAcceptanceEvidenceSource,
    NegativeAcceptanceVerifierSource,
    ProductionNegativeAcceptancePackageError,
    materialize_production_negative_acceptance_package,
    verify_production_negative_acceptance_package,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
)
from tests.ambit.test_production_negative_acceptance import plan, results


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(
    root: Path,
) -> tuple[
    tuple[NegativeAcceptanceCellResult, ...],
    tuple[NegativeAcceptanceEvidenceSource, ...],
    tuple[NegativeAcceptanceVerifierSource, ...],
    Path,
]:
    observed = []
    sources = []
    verifiers = []
    for result in results():
        payload = (
            f'{{"cell":"{result.cell.value}","observed":true}}\n'
        ).encode()
        path = root / f"{result.cell.value}.json"
        path.write_bytes(payload)
        verifier_payload = (
            f'# verifier for {result.cell.value}\nCELL = "{result.cell.value}"\n'
        ).encode()
        verifier_path = root / f"verify-{result.cell.value}.py"
        verifier_path.write_bytes(verifier_payload)
        observed.append(
            result.__class__(
                cell=result.cell,
                source=result.source,
                observed_outcome=result.observed_outcome,
                evidence_schema_version=result.evidence_schema_version,
                evidence_sha256=_digest(payload),
                verifier_sha256=_digest(verifier_payload),
                disposition=result.disposition,
                reason_code=result.reason_code,
            )
        )
        sources.append(NegativeAcceptanceEvidenceSource(result.cell, path))
        verifiers.append(
            NegativeAcceptanceVerifierSource(result.cell, verifier_path)
        )
    evaluator = Path(evaluator_module.__file__).resolve()
    return tuple(observed), tuple(sources), tuple(verifiers), evaluator


def test_materializes_and_replays_exact_negative_campaign(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    destination = tmp_path / "negative-acceptance"

    created = materialize_production_negative_acceptance_package(
        plan=plan(),
        results=observed,
        evidence_sources=sources,
        verifier_sources=verifiers,
        evaluator_path=evaluator,
        destination=destination,
    )
    replayed = verify_production_negative_acceptance_package(
        directory=destination,
        evaluator_path=evaluator,
    )

    assert created == replayed
    assert created.report.qualified is True
    assert len(tuple((destination / "evidence").iterdir())) == 10
    assert len(tuple((destination / "verifiers").iterdir())) == 10


def test_rejects_evidence_digest_disagreement(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    sources[0].path.write_text("changed\n", encoding="utf-8")

    with pytest.raises(
        ProductionNegativeAcceptancePackageError,
        match="evidence digest disagrees",
    ):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=sources,
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=tmp_path / "digest-disagreement",
        )


def test_rejects_incomplete_evidence_source_set(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)

    with pytest.raises(
        ProductionNegativeAcceptancePackageError,
        match="exactly match",
    ):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=sources[:-1],
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=tmp_path / "incomplete",
        )


def test_rejects_verifier_digest_disagreement(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    verifiers[0].path.write_text("changed\n", encoding="utf-8")

    with pytest.raises(
        ProductionNegativeAcceptancePackageError,
        match="verifier digest disagrees",
    ):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=sources,
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=tmp_path / "verifier-digest-disagreement",
        )


def test_replay_rejects_manifest_consistent_report_substitution(
    tmp_path: Path,
) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    destination = tmp_path / "negative-acceptance"
    materialize_production_negative_acceptance_package(
        plan=plan(),
        results=observed,
        evidence_sources=sources,
        verifier_sources=verifiers,
        evaluator_path=evaluator,
        destination=destination,
    )
    report = destination / "negative-acceptance-report.json"
    report.chmod(0o600)
    report.write_bytes(
        report.read_bytes().replace(
            b'"qualified":true',
            b'"qualified":false',
        )
    )
    payloads = {
        str(path.relative_to(destination)): path.read_bytes()
        for path in destination.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    manifest = "".join(
        f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
    )
    checksum = destination / "SHA256SUMS"
    checksum.chmod(0o600)
    checksum.write_text(manifest, encoding="ascii")

    with pytest.raises(ProductionNegativeAcceptancePackageError):
        verify_production_negative_acceptance_package(
            directory=destination,
            evaluator_path=evaluator,
        )


def test_replay_rejects_changed_evaluator_identity(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    destination = tmp_path / "negative-acceptance"
    materialize_production_negative_acceptance_package(
        plan=plan(),
        results=observed,
        evidence_sources=sources,
        verifier_sources=verifiers,
        evaluator_path=evaluator,
        destination=destination,
    )
    changed = tmp_path / "changed-evaluator.py"
    changed.write_bytes(evaluator.read_bytes() + b"\n# changed\n")

    with pytest.raises(
        ProductionNegativeAcceptancePackageError,
        match="loaded implementation",
    ):
        verify_production_negative_acceptance_package(
            directory=destination,
            evaluator_path=changed,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    destination = tmp_path / "negative-acceptance"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=sources,
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=sources,
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=destination,
        )


def test_source_key_is_the_frozen_cell_identity(tmp_path: Path) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    changed = list(sources)
    changed[0] = NegativeAcceptanceEvidenceSource(
        NegativeAcceptanceCell.WORKLOAD_TIMEOUT,
        changed[0].path,
    )
    with pytest.raises(ProductionNegativeAcceptancePackageError):
        materialize_production_negative_acceptance_package(
            plan=plan(),
            results=observed,
            evidence_sources=tuple(changed),
            verifier_sources=verifiers,
            evaluator_path=evaluator,
            destination=tmp_path / "wrong-cell",
        )
