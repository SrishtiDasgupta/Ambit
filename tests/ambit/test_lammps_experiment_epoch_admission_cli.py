from __future__ import annotations

import json
from pathlib import Path

from src.ambit.lammps_experiment_epoch_admission_cli import main
from tests.ambit.test_lammps_experiment_epoch_admission import _complete_evidence


ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "src/ambit/lammps_experiment_epoch_admission.py"
PACKAGE = ROOT / "src/ambit/lammps_experiment_epoch_admission_package.py"
CLI = ROOT / "src/ambit/lammps_experiment_epoch_admission_cli.py"
READINESS_PACKAGE = ROOT / "src/ambit/experiment_readiness_package.py"
EVALUATOR = ROOT / "src/ambit/experiment_readiness.py"


def test_cli_creates_and_replays_blocked_epoch(tmp_path: Path, capsys: object) -> None:
    compatibility_epoch, payloads = _complete_evidence()
    del payloads["authority-measurement"]
    payloads.pop("admission-adapter")
    payloads.pop("admission-package")
    payloads.pop("admission-cli")
    payloads.pop("readiness-package")
    destination = tmp_path / "blocked-epoch"
    argv = [
        "create",
        "lammps-experiment-epoch-20261102-003",
        compatibility_epoch,
        str(destination),
        "--adapter",
        str(ADAPTER),
        "--evaluator",
        str(EVALUATOR),
        "--package",
        str(PACKAGE),
        "--cli",
        str(CLI),
        "--readiness-package",
        str(READINESS_PACKAGE),
    ]
    for role, payload in payloads.items():
        path = tmp_path / f"{role}.source"
        path.write_bytes(payload)
        argv.extend(["--evidence-source", role, str(path)])

    assert main(argv) == 0
    created = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert created["disposition"] == "blocked"
    assert created["blocker_codes"] == [
        "g9-interpretation-missing-authority-measurement"
    ]

    assert main(
        [
            "verify",
            str(destination),
            "--adapter",
            str(ADAPTER),
            "--evaluator",
            str(EVALUATOR),
            "--package",
            str(PACKAGE),
            "--cli",
            str(CLI),
            "--readiness-package",
            str(READINESS_PACKAGE),
        ]
    ) == 0
    assert json.loads(capsys.readouterr().out) == created  # type: ignore[attr-defined]
