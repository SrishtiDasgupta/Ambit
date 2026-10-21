from __future__ import annotations

from pathlib import Path

import pytest

import src.ambit.production_negative_slurm_verifier as verifier_module

from src.ambit.production_negative_slurm_package import (
    ProductionNegativeSlurmPackageError,
    materialize_production_negative_slurm_package,
    verify_production_negative_slurm_package,
    verify_production_negative_slurm_source,
)
from src.ambit.production_slurm_terminal_observer import (
    ProductionSlurmTerminalObserverError,
    observe_production_slurm_terminal,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceSource,
)
from tests.ambit.test_production_slurm_terminal_observer import (
    Clock,
    Runner,
    configuration,
)


def _source(tmp_path: Path, cell: NegativeAcceptanceCell) -> Path:
    tmp_path.mkdir(mode=0o700, parents=True)
    context, config = configuration(
        tmp_path,
        attempts=(
            2
            if cell is NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING
            else 3
        ),
    )
    if cell is NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING:
        with pytest.raises(ProductionSlurmTerminalObserverError):
            observe_production_slurm_terminal(
                configuration=config,
                runner=Runner(context.ready.subject.job_id, ("RUNNING",)),
                clock=Clock(),
                sleeper=lambda _: None,
            )
        return config.destination.with_name(config.destination.name + ".partial")
    if cell is NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION:
        with pytest.raises(ProductionSlurmTerminalObserverError):
            observe_production_slurm_terminal(
                configuration=config,
                runner=Runner(
                    context.ready.subject.job_id,
                    ("COMPLETED",),
                    substitute_after_accounting=config.sacct_path,
                ),
                clock=Clock(),
                sleeper=lambda _: None,
            )
        return config.destination.with_name(config.destination.name + ".partial")
    states = (
        ("RUNNING", "COMPLETED")
        if cell is NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
        else ("COMPLETED",)
    )
    observed = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(
            context.ready.subject.job_id,
            states,
            final_job_empty=(
                cell is NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB
            ),
        ),
        clock=Clock(),
        sleeper=lambda _: None,
    )
    return observed.directory


@pytest.mark.parametrize(
    "cell",
    (
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    ),
)
def test_materializes_and_replays_complete_slurm_cell_package(
    tmp_path: Path,
    cell: NegativeAcceptanceCell,
) -> None:
    source = _source(tmp_path / cell.value, cell)
    destination = tmp_path / f"package-{cell.value}"
    verifier = Path(verifier_module.__file__).resolve()

    created = materialize_production_negative_slurm_package(
        cell=cell,
        slurm_source=source,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_slurm_package(
        directory=destination,
        verifier_path=verifier,
    )

    assert created == replayed
    assert created.verification.result.cell is cell
    assert created.verification.result.evidence_sha256


def test_replay_rejects_copied_source_tampering(tmp_path: Path) -> None:
    cell = NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
    source = _source(tmp_path / "source-run", cell)
    destination = tmp_path / "cell-package"
    verifier = Path(verifier_module.__file__).resolve()
    materialize_production_negative_slurm_package(
        cell=cell,
        slurm_source=source,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=verifier,
        destination=destination,
    )
    target = destination / "source" / "provenance.json"
    target.chmod(0o600)
    target.write_bytes(target.read_bytes() + b"changed")

    with pytest.raises(ProductionNegativeSlurmPackageError):
        verify_production_negative_slurm_package(
            directory=destination,
            verifier_path=verifier,
        )


def test_declared_source_can_be_replayed_before_packaging(tmp_path: Path) -> None:
    cell = NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB
    source = _source(tmp_path / "source-run", cell)
    verifier = Path(verifier_module.__file__).resolve()

    verified = verify_production_negative_slurm_source(
        cell=cell,
        slurm_source=source,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=verifier,
    )

    assert verified.result.cell is cell
    assert verified.result.source is NegativeAcceptanceSource.QUALIFICATION_FIXTURE
    assert verified.result.evidence_sha256


def test_replay_rejects_changed_loaded_verifier(tmp_path: Path) -> None:
    cell = NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB
    source = _source(tmp_path / "source-run", cell)
    destination = tmp_path / "cell-package"
    verifier = Path(verifier_module.__file__).resolve()
    materialize_production_negative_slurm_package(
        cell=cell,
        slurm_source=source,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=verifier,
        destination=destination,
    )
    changed = tmp_path / "changed-verifier.py"
    changed.write_bytes(verifier.read_bytes() + b"\n# changed\n")

    with pytest.raises(
        ProductionNegativeSlurmPackageError,
        match="loaded implementation",
    ):
        verify_production_negative_slurm_package(
            directory=destination,
            verifier_path=changed,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    cell = NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB
    source = _source(tmp_path / "source-run", cell)
    verifier = Path(verifier_module.__file__).resolve()
    destination = tmp_path / "cell-package"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_negative_slurm_package(
            cell=cell,
            slurm_source=source,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_path=verifier,
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_slurm_package(
            cell=cell,
            slurm_source=source,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_path=verifier,
            destination=destination,
        )
