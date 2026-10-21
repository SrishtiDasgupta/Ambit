from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

import src.ambit.production_negative_slurm_fixture as fixture_module
import src.ambit.production_negative_slurm_verifier as verifier_module

from src.ambit.production_negative_slurm_fixture import (
    ProductionNegativeSlurmFixtureError,
    materialize_production_negative_slurm_fixture,
    verify_production_negative_slurm_fixture,
)
from src.ambit.schemas.production_negative_acceptance import (
    EXPECTED_OUTCOME_BY_CELL,
    NegativeAcceptanceCell,
    NegativeAcceptanceSource,
)
from tests.ambit.test_production_slurm_terminal_observer import (
    Runner,
    configuration,
)


_CELLS = (
    NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
    NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
    NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
    NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
)


def _materialize(
    tmp_path: Path,
    cell: NegativeAcceptanceCell,
    monkeypatch: pytest.MonkeyPatch,
):
    source = tmp_path / "coordination"
    source.mkdir(mode=0o700)
    context, observer = configuration(source)
    command = Runner(context.ready.subject.job_id, ("COMPLETED",))

    def run(argv, timeout_seconds, *, uid, gid):
        assert uid == 1001
        assert gid == 1002
        return command(argv, timeout_seconds)

    monkeypatch.setattr(
        fixture_module,
        "run_slurm_command_as_identity",
        run,
    )
    generator = Path(fixture_module.__file__).resolve()
    verifier = Path(verifier_module.__file__).resolve()
    destination = tmp_path / "fixture"
    result = materialize_production_negative_slurm_fixture(
        cell=cell,
        coordination_root=source,
        compatibility_manifest_path=observer.compatibility_manifest_path,
        workload_observation_relative_path=(
            observer.workload_observation_relative_path
        ),
        handoff_relative_path=observer.handoff_relative_path,
        destination=destination,
        scontrol_path=observer.scontrol_path,
        scontrol_sha256=observer.scontrol_sha256,
        sacct_path=observer.sacct_path,
        sacct_sha256=observer.sacct_sha256,
        cluster_name=observer.cluster_name,
        slurm_version=observer.slurm_version,
        collector_host=observer.collector_host,
        command_uid=1001,
        command_gid=1002,
        generator_path=generator,
        verifier_path=verifier,
    )
    return result, generator, verifier


@pytest.mark.parametrize("cell", _CELLS)
def test_materializes_and_replays_source_bound_fixture(
    tmp_path: Path,
    cell: NegativeAcceptanceCell,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created, generator, verifier = _materialize(tmp_path, cell, monkeypatch)
    replayed = verify_production_negative_slurm_fixture(
        directory=created.directory,
        generator_path=generator,
        verifier_path=verifier,
    )

    assert replayed == created
    assert created.verification.result.cell is cell
    assert created.verification.result.source is (
        NegativeAcceptanceSource.QUALIFICATION_FIXTURE
    )
    assert created.verification.result.observed_outcome is EXPECTED_OUTCOME_BY_CELL[cell]
    assert created.directory.name.endswith(".partial") is (
        cell
        in {
            NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
            NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
        }
    )
    assert created.directory.joinpath(
        "qualification", "fixture-generator.py"
    ).read_bytes() == generator.read_bytes()


def test_fixture_replay_rejects_generator_substitution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created, generator, verifier = _materialize(
        tmp_path,
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        monkeypatch,
    )
    copied = created.directory / "qualification" / "fixture-generator.py"
    copied.write_bytes(copied.read_bytes() + b"\n# substituted\n")

    with pytest.raises(
        ProductionNegativeSlurmFixtureError,
        match="provenance disagrees",
    ):
        verify_production_negative_slurm_fixture(
            directory=created.directory,
            generator_path=generator,
            verifier_path=verifier,
        )


def test_fixture_refuses_changed_declared_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "coordination"
    source.mkdir(mode=0o700)
    _, observer = configuration(source)
    generator = Path(fixture_module.__file__).resolve()
    verifier = Path(verifier_module.__file__).resolve()

    with pytest.raises(
        ProductionNegativeSlurmFixtureError,
        match="command identity disagrees",
    ):
        materialize_production_negative_slurm_fixture(
            cell=NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
            coordination_root=source,
            compatibility_manifest_path=observer.compatibility_manifest_path,
            workload_observation_relative_path=(
                observer.workload_observation_relative_path
            ),
            handoff_relative_path=observer.handoff_relative_path,
            destination=tmp_path / "fixture",
            scontrol_path=observer.scontrol_path,
            scontrol_sha256=hashlib.sha256(b"changed").hexdigest(),
            sacct_path=observer.sacct_path,
            sacct_sha256=observer.sacct_sha256,
            cluster_name=observer.cluster_name,
            slurm_version=observer.slurm_version,
            collector_host=observer.collector_host,
            command_uid=1001,
            command_gid=1002,
            generator_path=generator,
            verifier_path=verifier,
        )
