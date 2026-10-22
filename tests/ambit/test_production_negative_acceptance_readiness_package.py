from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

import src.ambit.production_negative_acceptance_readiness as adapter_module

from src.ambit.production_negative_acceptance_package import (
    materialize_production_negative_acceptance_package,
)
from src.ambit.production_negative_acceptance_readiness_package import (
    ProductionNegativeAcceptanceReadinessPackageError,
    materialize_production_negative_acceptance_readiness_package,
    verify_production_negative_acceptance_readiness_package,
)
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
)
from tests.ambit.test_production_negative_acceptance import plan
from tests.ambit.test_production_negative_acceptance_package import _inputs


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _source(root: Path) -> tuple[Path, Path, Path, str]:
    observed, sources, verifiers, evaluator = _inputs(root)
    source = root / "negative-acceptance"
    materialize_production_negative_acceptance_package(
        plan=plan(),
        results=observed,
        evidence_sources=sources,
        verifier_sources=verifiers,
        evaluator_path=evaluator,
        destination=source,
    )
    adapter = Path(adapter_module.__file__).resolve()
    manifest_sha256 = _digest((source / "SHA256SUMS").read_bytes())
    return source, evaluator, adapter, manifest_sha256


def test_materializes_and_replays_source_bound_g10_package(tmp_path: Path) -> None:
    source, evaluator, adapter, manifest_sha256 = _source(tmp_path)
    destination = tmp_path / "g10"
    epoch = plan().compatibility_epoch

    created = materialize_production_negative_acceptance_readiness_package(
        source_package=source,
        source_manifest_sha256=manifest_sha256,
        expected_compatibility_epoch=epoch,
        artifact_id="production-negative-acceptance",
        evaluator_path=evaluator,
        adapter_path=adapter,
        destination=destination,
    )
    replayed = verify_production_negative_acceptance_readiness_package(
        directory=destination,
        source_package=source,
        source_manifest_sha256=manifest_sha256,
        expected_compatibility_epoch=epoch,
        artifact_id="production-negative-acceptance",
        evaluator_path=evaluator,
        adapter_path=adapter,
    )

    assert replayed == created
    assert created.assessment.gate is ExperimentReadinessGate.G10_OPERATIONS
    assert created.assessment.disposition is ExperimentReadinessGateDisposition.PASS
    assert (destination / "negative-acceptance-report.json").read_bytes() == (
        source / "negative-acceptance-report.json"
    ).read_bytes()
    assert (destination / "source-negative-acceptance-SHA256SUMS").read_bytes() == (
        source / "SHA256SUMS"
    ).read_bytes()


def test_replay_rejects_source_package_substitution(tmp_path: Path) -> None:
    source, evaluator, adapter, manifest_sha256 = _source(tmp_path)
    destination = tmp_path / "g10"
    materialize_production_negative_acceptance_readiness_package(
        source_package=source,
        source_manifest_sha256=manifest_sha256,
        expected_compatibility_epoch=plan().compatibility_epoch,
        artifact_id="production-negative-acceptance",
        evaluator_path=evaluator,
        adapter_path=adapter,
        destination=destination,
    )

    with pytest.raises(
        ProductionNegativeAcceptanceReadinessPackageError,
        match="source manifest digest disagrees",
    ):
        verify_production_negative_acceptance_readiness_package(
            directory=destination,
            source_package=source,
            source_manifest_sha256="0" * 64,
            expected_compatibility_epoch=plan().compatibility_epoch,
            artifact_id="production-negative-acceptance",
            evaluator_path=evaluator,
            adapter_path=adapter,
        )


def test_replay_rejects_changed_loaded_adapter(tmp_path: Path) -> None:
    source, evaluator, adapter, manifest_sha256 = _source(tmp_path)
    destination = tmp_path / "g10"
    materialize_production_negative_acceptance_readiness_package(
        source_package=source,
        source_manifest_sha256=manifest_sha256,
        expected_compatibility_epoch=plan().compatibility_epoch,
        artifact_id="production-negative-acceptance",
        evaluator_path=evaluator,
        adapter_path=adapter,
        destination=destination,
    )
    changed = tmp_path / "changed-adapter.py"
    changed.write_bytes(adapter.read_bytes() + b"\n# changed\n")

    with pytest.raises(
        ProductionNegativeAcceptanceReadinessPackageError,
        match="adapter source disagrees",
    ):
        verify_production_negative_acceptance_readiness_package(
            directory=destination,
            source_package=source,
            source_manifest_sha256=manifest_sha256,
            expected_compatibility_epoch=plan().compatibility_epoch,
            artifact_id="production-negative-acceptance",
            evaluator_path=evaluator,
            adapter_path=changed,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    source, evaluator, adapter, manifest_sha256 = _source(tmp_path)
    destination = tmp_path / "g10"
    destination.mkdir()
    arguments = dict(
        source_package=source,
        source_manifest_sha256=manifest_sha256,
        expected_compatibility_epoch=plan().compatibility_epoch,
        artifact_id="production-negative-acceptance",
        evaluator_path=evaluator,
        adapter_path=adapter,
        destination=destination,
    )
    with pytest.raises(FileExistsError):
        materialize_production_negative_acceptance_readiness_package(**arguments)
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_acceptance_readiness_package(**arguments)
