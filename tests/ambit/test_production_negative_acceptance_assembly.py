from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_negative_acceptance as evaluator_module
import src.ambit.production_negative_acceptance_assembly as assembly_module
from src.ambit.production_negative_acceptance_assembly import (
    NegativeAcceptancePackageSource,
    NegativeAcceptanceReplayImplementations,
    ProductionNegativeAcceptanceAssemblyError,
    assemble_production_negative_acceptance_package,
    verify_production_negative_acceptance_assembly,
)
from src.ambit.production_negative_acceptance_assembly_cli import main
from src.ambit.schemas.production_negative_acceptance import (
    EXPECTED_OUTCOME_BY_CELL,
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptancePlan,
    NegativeAcceptanceSource,
)
from src.ambit.storage.json_production_negative_acceptance import (
    encode_negative_acceptance_plan,
)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _source(cell: NegativeAcceptanceCell) -> NegativeAcceptanceSource:
    if cell in {
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    }:
        return NegativeAcceptanceSource.QUALIFICATION_FIXTURE
    if cell in {
        NegativeAcceptanceCell.MISSING_EVIDENCE,
        NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
    }:
        return NegativeAcceptanceSource.DISPOSABLE_COPY
    return NegativeAcceptanceSource.NATIVE_PLATFORM


def _inputs(
    root: Path,
) -> tuple[
    NegativeAcceptancePlan,
    tuple[NegativeAcceptancePackageSource, ...],
    dict[NegativeAcceptanceCell, NegativeAcceptanceCellResult],
]:
    package_sources = []
    results = {}
    for index, cell in enumerate(NegativeAcceptanceCell, start=1):
        package = root / cell.value
        package.mkdir()
        evidence = f'{{"cell":"{cell.value}","index":{index}}}\n'.encode()
        verifier = f'# verifier for {cell.value}\n'.encode()
        evidence_path = package / {
            NegativeAcceptanceCell.WORKLOAD_TIMEOUT: (
                "source/timeout-evidence.json"
            ),
            NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE: (
                "source/collector-failure-evidence.json"
            ),
        }.get(cell, "negative-cell-evidence.json")
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_bytes(evidence)
        (package / "verifier.py").write_bytes(verifier)
        manifest = (
            f"{_sha256(evidence)}  {evidence_path.relative_to(package)}\n"
        ).encode()
        (package / "SHA256SUMS").write_bytes(manifest)
        results[cell] = NegativeAcceptanceCellResult(
            cell=cell,
            source=_source(cell),
            observed_outcome=EXPECTED_OUTCOME_BY_CELL[cell],
            evidence_schema_version="ambit.test-negative-evidence/v0.1",
            evidence_sha256=_sha256(evidence),
            verifier_sha256=_sha256(verifier),
            disposition=NegativeAcceptanceDisposition.PASSED,
            reason_code=None,
        )
        package_sources.append(
            NegativeAcceptancePackageSource(cell, package, _sha256(manifest))
        )
    plan = NegativeAcceptancePlan(
        campaign_id="production-negative-acceptance-20261022-001",
        compatibility_epoch="compatibility-sha256:" + "a" * 64,
        platform_class="white-lion",
        created_at_utc=datetime(2026, 10, 22, tzinfo=timezone.utc),
        sources=tuple((cell, _source(cell)) for cell in NegativeAcceptanceCell),
    )
    return plan, tuple(package_sources), results


def _implementations(root: Path) -> NegativeAcceptanceReplayImplementations:
    paths = []
    for name in (
        "slurm",
        "cancellation",
        "timeout",
        "collector-failure",
        "interruption-target",
        "interruption",
        "sensor-bundle-target",
        "sensor-bundle-fault",
    ):
        path = root / f"{name}.py"
        path.write_text(f"# {name}\n", encoding="utf-8")
        paths.append(path)
    return NegativeAcceptanceReplayImplementations(*paths)


def _install_replayers(
    monkeypatch: pytest.MonkeyPatch,
    results: dict[NegativeAcceptanceCell, NegativeAcceptanceCellResult],
) -> list[NegativeAcceptanceCell]:
    calls: list[NegativeAcceptanceCell] = []

    def slurm(*, directory: Path, verifier_path: Path):
        cell = NegativeAcceptanceCell(directory.name)
        calls.append(cell)
        return SimpleNamespace(verification=SimpleNamespace(result=results[cell]))

    def single(directory: Path, *, verifier_path: Path):
        cell = NegativeAcceptanceCell(directory.name)
        calls.append(cell)
        return SimpleNamespace(result=results[cell])

    def cancellation(*, directory: Path, verifier_path: Path):
        return single(directory, verifier_path=verifier_path)

    def interruption(
        *, directory: Path, target_verifier_path: Path, verifier_path: Path
    ):
        cell = NegativeAcceptanceCell(directory.name)
        calls.append(cell)
        return SimpleNamespace(result=results[cell])

    def sensor(
        *, directory: Path, target_verifier_path: Path, verifier_path: Path
    ):
        cell = NegativeAcceptanceCell(directory.name)
        calls.append(cell)
        return SimpleNamespace(verification=SimpleNamespace(result=results[cell]))

    monkeypatch.setattr(assembly_module, "verify_production_negative_slurm_package", slurm)
    monkeypatch.setattr(
        assembly_module,
        "verify_production_negative_cancellation_package",
        cancellation,
    )
    monkeypatch.setattr(assembly_module, "verify_production_negative_timeout_package", single)
    monkeypatch.setattr(
        assembly_module,
        "verify_production_negative_collector_failure_package",
        single,
    )
    monkeypatch.setattr(
        assembly_module,
        "verify_production_negative_interruption_package",
        interruption,
    )
    monkeypatch.setattr(
        assembly_module,
        "verify_production_negative_sensor_bundle_fault",
        sensor,
    )
    return calls


def test_replays_every_cell_package_before_exact_ten_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, sources, results = _inputs(tmp_path)
    implementations = _implementations(tmp_path)
    calls = _install_replayers(monkeypatch, results)
    destination = tmp_path / "acceptance"

    created = assemble_production_negative_acceptance_package(
        plan=plan,
        package_sources=sources,
        implementations=implementations,
        evaluator_path=Path(evaluator_module.__file__).resolve(),
        destination=destination,
    )
    replayed = verify_production_negative_acceptance_assembly(
        directory=destination,
        package_sources=sources,
        implementations=implementations,
        evaluator_path=Path(evaluator_module.__file__).resolve(),
    )

    assert calls == list(NegativeAcceptanceCell) * 2
    assert created == replayed
    assert replayed.report.qualified is True
    assert replayed.report.result_count == 10
    assert (
        destination / "evidence/n06-workload-timeout.evidence"
    ).read_bytes() == (
        sources[5].directory / "source/timeout-evidence.json"
    ).read_bytes()
    assert (
        destination / "evidence/n07-collector-terminal-failure.evidence"
    ).read_bytes() == (
        sources[6].directory / "source/collector-failure-evidence.json"
    ).read_bytes()


def test_rejects_package_result_for_a_different_cell(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, sources, results = _inputs(tmp_path)
    implementations = _implementations(tmp_path)
    _install_replayers(monkeypatch, results)
    wrong = results[NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING]

    def wrong_slurm(*, directory: Path, verifier_path: Path):
        return SimpleNamespace(verification=SimpleNamespace(result=wrong))

    monkeypatch.setattr(
        assembly_module,
        "verify_production_negative_slurm_package",
        wrong_slurm,
    )

    with pytest.raises(
        ProductionNegativeAcceptanceAssemblyError,
        match="replayed result disagrees with declared cell",
    ):
        assemble_production_negative_acceptance_package(
            plan=plan,
            package_sources=sources,
            implementations=implementations,
            evaluator_path=Path(evaluator_module.__file__).resolve(),
            destination=tmp_path / "wrong-cell",
        )


def test_rejects_changed_declared_source_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, sources, results = _inputs(tmp_path)
    _install_replayers(monkeypatch, results)
    (sources[0].directory / "SHA256SUMS").write_text(
        "changed\n", encoding="utf-8"
    )

    with pytest.raises(
        ProductionNegativeAcceptanceAssemblyError,
        match="source manifest digest disagrees",
    ):
        assemble_production_negative_acceptance_package(
            plan=plan,
            package_sources=sources,
            implementations=_implementations(tmp_path),
            evaluator_path=Path(evaluator_module.__file__).resolve(),
            destination=tmp_path / "changed-manifest",
        )


def test_requires_exact_frozen_package_source_order(tmp_path: Path) -> None:
    plan, sources, _ = _inputs(tmp_path)

    with pytest.raises(
        ProductionNegativeAcceptanceAssemblyError,
        match="exactly match the frozen cells",
    ):
        assemble_production_negative_acceptance_package(
            plan=plan,
            package_sources=sources[:-1],
            implementations=_implementations(tmp_path),
            evaluator_path=Path(evaluator_module.__file__).resolve(),
            destination=tmp_path / "incomplete",
        )


def test_semantic_replay_rejects_changed_source_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, sources, results = _inputs(tmp_path)
    implementations = _implementations(tmp_path)
    _install_replayers(monkeypatch, results)
    destination = tmp_path / "acceptance"
    assemble_production_negative_acceptance_package(
        plan=plan,
        package_sources=sources,
        implementations=implementations,
        evaluator_path=Path(evaluator_module.__file__).resolve(),
        destination=destination,
    )
    original = results[NegativeAcceptanceCell.WORKLOAD_TIMEOUT]
    results[NegativeAcceptanceCell.WORKLOAD_TIMEOUT] = original.__class__(
        cell=original.cell,
        source=original.source,
        observed_outcome=original.observed_outcome,
        evidence_schema_version=original.evidence_schema_version,
        evidence_sha256="f" * 64,
        verifier_sha256=original.verifier_sha256,
        disposition=original.disposition,
        reason_code=original.reason_code,
    )

    with pytest.raises(
        ProductionNegativeAcceptanceAssemblyError,
        match="replayed source results disagree",
    ):
        verify_production_negative_acceptance_assembly(
            directory=destination,
            package_sources=sources,
            implementations=implementations,
            evaluator_path=Path(evaluator_module.__file__).resolve(),
        )


def test_cli_assembles_and_replays_exact_ten_packages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan, sources, results = _inputs(tmp_path)
    implementations = _implementations(tmp_path)
    _install_replayers(monkeypatch, results)
    plan_path = tmp_path / "plan.json"
    plan_payload = encode_negative_acceptance_plan(plan)
    plan_path.write_bytes(plan_payload)
    destination = tmp_path / "cli-acceptance"
    arguments = [
        "create",
        str(plan_path),
        str(destination),
        "--plan-sha256",
        _sha256(plan_payload),
        "--evaluator",
        str(Path(evaluator_module.__file__).resolve()),
        "--slurm-verifier",
        str(implementations.slurm_verifier),
        "--cancellation-verifier",
        str(implementations.cancellation_verifier),
        "--timeout-verifier",
        str(implementations.timeout_verifier),
        "--collector-failure-verifier",
        str(implementations.collector_failure_verifier),
        "--interruption-target-verifier",
        str(implementations.interruption_target_verifier),
        "--interruption-verifier",
        str(implementations.interruption_verifier),
        "--sensor-bundle-target-verifier",
        str(implementations.sensor_bundle_target_verifier),
        "--sensor-bundle-fault-verifier",
        str(implementations.sensor_bundle_fault_verifier),
    ]
    for source in sources:
        arguments.extend(
            [
                "--cell-package",
                source.cell.value,
                str(source.directory),
                source.manifest_sha256,
            ]
        )

    assert main(arguments) == 0
    report = capsys.readouterr().out
    assert '"qualified":true' in report
    assert '"result_count":10' in report
