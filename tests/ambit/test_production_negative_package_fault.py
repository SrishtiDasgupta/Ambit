from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.production_negative_package_fault as fault_module
import src.ambit.production_negative_slurm_package as package_module
import src.ambit.production_negative_slurm_verifier as cell_verifier_module

from src.ambit.production_negative_package_fault import (
    ProductionNegativePackageFaultError,
    materialize_production_negative_package_fault,
    verify_production_negative_package_fault,
)
from src.ambit.production_negative_slurm_package import (
    materialize_production_negative_slurm_package,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from tests.ambit.test_production_negative_slurm_package import _source


def _paths() -> tuple[Path, Path, Path]:
    return (
        Path(package_module.__file__).resolve(),
        Path(cell_verifier_module.__file__).resolve(),
        Path(fault_module.__file__).resolve(),
    )


def _baseline(tmp_path: Path) -> Path:
    source = _source(
        tmp_path / "n01-source",
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
    )
    destination = tmp_path / "n01-package"
    _, cell_verifier, _ = _paths()
    materialize_production_negative_slurm_package(
        cell=NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        slurm_source=source,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=cell_verifier,
        destination=destination,
    )
    return destination


@pytest.mark.parametrize(
    (
        "cell",
        "outcome",
        "outer_manifest_consistent",
        "rejection_reason_code",
    ),
    (
        (
            NegativeAcceptanceCell.MISSING_EVIDENCE,
            NegativeAcceptanceOutcome.BLOCKED_MISSING_EVIDENCE,
            False,
            "missing-required-package-member",
        ),
        (
            NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
            NegativeAcceptanceOutcome.SEMANTIC_REPLAY_REJECTED_SUBSTITUTION,
            True,
            "nested-semantic-source-disagreement",
        ),
    ),
)
def test_materializes_and_replays_disposable_package_fault(
    tmp_path: Path,
    cell: NegativeAcceptanceCell,
    outcome: NegativeAcceptanceOutcome,
    outer_manifest_consistent: bool,
    rejection_reason_code: str,
) -> None:
    baseline = _baseline(tmp_path)
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / f"package-{cell.value}"

    created = materialize_production_negative_package_fault(
        cell=cell,
        baseline_package=baseline,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_package_fault(
        directory=destination,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
    )

    assert created == replayed
    assert created.verification.result.cell is cell
    assert created.verification.result.source is (
        NegativeAcceptanceSource.DISPOSABLE_COPY
    )
    assert created.verification.result.observed_outcome is outcome
    receipt = json.loads(created.verification.evidence_payload)
    assert receipt["baseline_cell"] == "n01-delayed-terminal-accounting"
    assert receipt["outer_manifest_consistent"] is outer_manifest_consistent
    assert receipt["replay_rejection"] == "target-package-replay-rejected"
    assert receipt["rejection_reason_code"] == rejection_reason_code
    assert hashlib.sha256(created.verification.evidence_payload).hexdigest() == (
        created.verification.result.evidence_sha256
    )


def test_missing_evidence_removes_only_declared_required_member(
    tmp_path: Path,
) -> None:
    baseline = _baseline(tmp_path)
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / "n09"
    materialize_production_negative_package_fault(
        cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
        baseline_package=baseline,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
        destination=destination,
    )

    assert (destination / "baseline-package" / "negative-cell-evidence.json").is_file()
    assert not (
        destination / "faulted-package" / "negative-cell-evidence.json"
    ).exists()


def test_manifest_consistent_substitution_reseals_only_disposable_copy(
    tmp_path: Path,
) -> None:
    baseline = _baseline(tmp_path)
    original_manifest = (baseline / "SHA256SUMS").read_bytes()
    original_provenance = (baseline / "source" / "provenance.json").read_bytes()
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / "n10"
    materialize_production_negative_package_fault(
        cell=NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
        baseline_package=baseline,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
        destination=destination,
    )

    assert (baseline / "SHA256SUMS").read_bytes() == original_manifest
    assert (baseline / "source" / "provenance.json").read_bytes() == original_provenance
    assert (
        destination / "faulted-package" / "source" / "provenance.json"
    ).read_bytes() != original_provenance
    assert (
        destination / "faulted-package" / "SHA256SUMS"
    ).read_bytes() != original_manifest


def test_replay_rejects_fault_evidence_tampering(tmp_path: Path) -> None:
    baseline = _baseline(tmp_path)
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / "n10"
    materialize_production_negative_package_fault(
        cell=NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
        baseline_package=baseline,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
        destination=destination,
    )
    target = destination / "negative-cell-evidence.json"
    target.chmod(0o600)
    target.write_bytes(target.read_bytes() + b"changed")

    with pytest.raises(ProductionNegativePackageFaultError):
        verify_production_negative_package_fault(
            directory=destination,
            target_package_verifier_path=package_verifier,
            target_cell_verifier_path=cell_verifier,
            verifier_path=verifier,
        )


def test_replay_rejects_changed_loaded_fault_verifier(tmp_path: Path) -> None:
    baseline = _baseline(tmp_path)
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / "n09"
    materialize_production_negative_package_fault(
        cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
        baseline_package=baseline,
        target_package_verifier_path=package_verifier,
        target_cell_verifier_path=cell_verifier,
        verifier_path=verifier,
        destination=destination,
    )
    changed = tmp_path / "changed.py"
    changed.write_bytes(verifier.read_bytes() + b"\n# changed\n")

    with pytest.raises(
        ProductionNegativePackageFaultError,
        match="loaded implementation",
    ):
        verify_production_negative_package_fault(
            directory=destination,
            target_package_verifier_path=package_verifier,
            target_cell_verifier_path=cell_verifier,
            verifier_path=changed,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    baseline = _baseline(tmp_path)
    package_verifier, cell_verifier, verifier = _paths()
    destination = tmp_path / "n09"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_negative_package_fault(
            cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
            baseline_package=baseline,
            target_package_verifier_path=package_verifier,
            target_cell_verifier_path=cell_verifier,
            verifier_path=verifier,
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_package_fault(
            cell=NegativeAcceptanceCell.MISSING_EVIDENCE,
            baseline_package=baseline,
            target_package_verifier_path=package_verifier,
            target_cell_verifier_path=cell_verifier,
            verifier_path=verifier,
            destination=destination,
        )
