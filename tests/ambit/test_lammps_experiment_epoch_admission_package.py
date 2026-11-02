from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.lammps_experiment_epoch_admission import (
    LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES,
)
from src.ambit.lammps_experiment_epoch_admission_package import (
    LammpsExperimentEpochAdmissionPackageError,
    LammpsExperimentEpochEvidenceSource,
    materialize_lammps_experiment_epoch_admission,
    verify_lammps_experiment_epoch_admission,
)
from src.ambit.schemas.experiment_readiness import ExperimentReadinessDisposition
from tests.ambit.test_lammps_experiment_epoch_admission import _complete_evidence


ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "src/ambit/lammps_experiment_epoch_admission.py"
PACKAGE = ROOT / "src/ambit/lammps_experiment_epoch_admission_package.py"
CLI = ROOT / "src/ambit/lammps_experiment_epoch_admission_cli.py"
READINESS_PACKAGE = ROOT / "src/ambit/experiment_readiness_package.py"
EVALUATOR = ROOT / "src/ambit/experiment_readiness.py"


def _sources(
    tmp_path: Path,
) -> tuple[str, tuple[LammpsExperimentEpochEvidenceSource, ...]]:
    compatibility_epoch, payloads = _complete_evidence()
    result = []
    for role, payload in payloads.items():
        if role in {
            "admission-adapter",
            "admission-package",
            "admission-cli",
            "readiness-package",
        }:
            continue
        path = tmp_path / f"{role}.source"
        path.write_bytes(payload)
        result.append(LammpsExperimentEpochEvidenceSource(role, path))
    return compatibility_epoch, tuple(result)


def test_materializes_and_semantically_replays_complete_epoch(tmp_path: Path) -> None:
    compatibility_epoch, sources = _sources(tmp_path)
    destination = tmp_path / "lammps-epoch"

    created = materialize_lammps_experiment_epoch_admission(
        epoch_id="lammps-experiment-epoch-20261102-001",
        compatibility_epoch=compatibility_epoch,
        evidence_sources=sources,
        adapter_path=ADAPTER,
        package_path=PACKAGE,
        cli_path=CLI,
        readiness_package_path=READINESS_PACKAGE,
        evaluator_path=EVALUATOR,
        destination=destination,
    )
    replayed = verify_lammps_experiment_epoch_admission(
        directory=destination,
        adapter_path=ADAPTER,
        package_path=PACKAGE,
        cli_path=CLI,
        readiness_package_path=READINESS_PACKAGE,
        evaluator_path=EVALUATOR,
    )

    assert created == replayed
    assert replayed.decision.disposition is (
        ExperimentReadinessDisposition.EXPERIMENT_READY
    )
    assert len(tuple((destination / "evidence").iterdir())) == len(
        LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES
    )


def test_missing_authority_measurement_publishes_blocked_not_ready(
    tmp_path: Path,
) -> None:
    compatibility_epoch, sources = _sources(tmp_path)
    sources = tuple(item for item in sources if item.role != "authority-measurement")

    result = materialize_lammps_experiment_epoch_admission(
        epoch_id="lammps-experiment-epoch-20261102-002",
        compatibility_epoch=compatibility_epoch,
        evidence_sources=sources,
        adapter_path=ADAPTER,
        package_path=PACKAGE,
        cli_path=CLI,
        readiness_package_path=READINESS_PACKAGE,
        evaluator_path=EVALUATOR,
        destination=tmp_path / "blocked-epoch",
    )

    assert result.decision.disposition is ExperimentReadinessDisposition.BLOCKED
    assert result.decision.blocker_codes == (
        "g9-interpretation-missing-authority-measurement",
    )


def test_replay_rejects_different_declared_package_source(tmp_path: Path) -> None:
    compatibility_epoch, sources = _sources(tmp_path)
    destination = tmp_path / "lammps-epoch"
    materialize_lammps_experiment_epoch_admission(
        epoch_id="lammps-experiment-epoch-20261102-003",
        compatibility_epoch=compatibility_epoch,
        evidence_sources=sources,
        adapter_path=ADAPTER,
        package_path=PACKAGE,
        cli_path=CLI,
        readiness_package_path=READINESS_PACKAGE,
        evaluator_path=EVALUATOR,
        destination=destination,
    )
    substituted = tmp_path / "substituted-package.py"
    substituted.write_bytes(PACKAGE.read_bytes() + b"\n# substituted\n")

    with pytest.raises(
        LammpsExperimentEpochAdmissionPackageError,
        match="implementation disagrees",
    ):
        verify_lammps_experiment_epoch_admission(
            directory=destination,
            adapter_path=ADAPTER,
            package_path=substituted,
            cli_path=CLI,
            readiness_package_path=READINESS_PACKAGE,
            evaluator_path=EVALUATOR,
        )
