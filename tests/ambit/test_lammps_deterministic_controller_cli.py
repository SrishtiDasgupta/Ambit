from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.lammps_deterministic_controller_cli as cli
from src.ambit.lammps_deterministic_controller import (
    LammpsDeterministicControllerDisposition,
    LammpsDeterministicControllerResult,
)
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source(tmp_path: Path, name: str, payload: bytes) -> tuple[str, str]:
    path = tmp_path / name
    path.write_bytes(payload)
    return str(path), digest(payload)


def arguments(tmp_path: Path) -> list[str]:
    values: list[str] = [
        "run",
        "lammps-controller-qualification-001",
        str(tmp_path / "controller-package"),
        str(tmp_path / "workspace"),
        str(tmp_path / "scratch"),
        "--scheduler-cluster",
        "white-lion",
        "--nodes",
        "4",
        "--mpi-ranks",
        "8",
        "--time-limit-seconds",
        "172800",
        "--initial-nodes",
        "4",
        "--initial-mpi-ranks",
        "8",
    ]
    for option, name in (
        ("sbatch", "sbatch"),
        ("scontrol", "scontrol"),
        ("scancel", "scancel"),
        ("srun", "srun"),
        ("apptainer", "apptainer"),
        ("shell", "bash"),
        ("sif", "image.sif"),
        ("task-input", "input.lammps"),
        ("restart-input", "restart.in"),
        ("task-specification", "specification.json"),
        ("validator", "validator.py"),
        ("normalizer", "normalizer.py"),
        ("system-prompt", "system-prompt.txt"),
        ("task-prompt", "task-prompt.txt"),
        ("tool-contract", "tool-contract.json"),
        ("state-machine", "state-machine.json"),
    ):
        path, sha256 = source(tmp_path, name, f"{name}\n".encode())
        values.extend((f"--{option}", path, f"--{option}-sha256", sha256))
    return values


def result(destination: Path) -> LammpsDeterministicControllerResult:
    return LammpsDeterministicControllerResult(
        destination=destination,
        run_id="lammps-controller-qualification-001",
        disposition=LammpsDeterministicControllerDisposition.SUCCEEDED,
        reason="controller-succeeded",
        final_stage=WorkflowStageV02.TERMINAL_SUCCESS,
        total_calls=8,
        submission_count=1,
        retry_count=0,
        journal_sha256="a" * 64,
        exchanges=(),
    )


def test_run_reports_created_and_replayed_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = arguments(tmp_path)
    expected = result(tmp_path / "controller-package")
    observed: dict[str, object] = {}

    def fake_run(arguments):
        observed["arguments"] = arguments
        return expected

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(
        cli, "verify_lammps_deterministic_controller_package", lambda path: expected
    )

    assert cli.main(argv) == 0
    report = json.loads(capsys.readouterr().out)

    assert report["verification"] == "pass"
    assert report["disposition"] == "succeeded"
    assert report["submission_count"] == 1
    assert report["retry_count"] == 0
    assert observed["arguments"].run_id == expected.run_id


def test_verify_reports_replayed_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    expected = result(tmp_path / "controller-package")
    monkeypatch.setattr(
        cli, "verify_lammps_deterministic_controller_package", lambda path: expected
    )

    assert cli.main(["verify", str(expected.destination)]) == 0
    assert json.loads(capsys.readouterr().out)["verification"] == "pass"


def test_run_rejects_a_changed_declared_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = arguments(tmp_path)
    index = argv.index("--task-prompt-sha256") + 1
    argv[index] = "0" * 64

    assert cli.main(argv) == 65
    assert "task prompt source disagrees" in capsys.readouterr().err


@pytest.mark.parametrize('excluded', [(), ('white-lion-node-small', 'white-lion-node1', 'white-lion-node2', 'white-lion-node3')])
def test_run_wires_exact_sources_into_the_production_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, excluded
) -> None:
    argv = arguments(tmp_path)
    for option, payload in (
        (
            "tool-contract",
            encode_workflow_tool_contract(lammps_workflow_tool_contract()),
        ),
        (
            "state-machine",
            encode_workflow_state_machine(lammps_workflow_state_machine()),
        ),
    ):
        path = Path(argv[argv.index(f"--{option}") + 1])
        path.write_bytes(payload)
        argv[argv.index(f"--{option}-sha256") + 1] = digest(payload)
    expected = result(tmp_path / "controller-package")
    observed: dict[str, object] = {}

    def fake_controller(**values):
        observed.update(values)
        return expected

    monkeypatch.setattr(cli, "run_lammps_deterministic_controller", fake_controller)

    argv.extend(["--min-nodes", "2"])
    for node in excluded:
        argv.extend(['--exclude-node', node])
    created = cli._run(cli.parser().parse_args(argv))

    assert created == expected
    assert observed["destination"] == expected.destination
    harness = observed["harness"]
    assert harness.facts.run_id == expected.run_id
    assert harness.facts.resources.min_nodes == 2
    assert harness.facts.resources.memory_per_node_mib == 1024
    assert harness.facts.resources.nodes == 4
    assert harness.facts.resources.mpi_ranks == 8
    configuration = harness._backend._scheduler._configuration
    assert configuration.excluded_nodes == excluded
    assert not hasattr(harness._backend._scheduler, "_durable_observation")
    assert observed["poll_interval_seconds"] == 30.0
    assert observed["initial_launch"].nodes == 4
    assert observed["initial_launch"].tasks == 8
    assert not hasattr(configuration, "admission_socket_path")


def test_hidden_negative_qualification_probe_is_wired_only_when_requested(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = arguments(tmp_path)
    argv.extend(
        (
            "--qualification-unrelated-attempt-id",
            "slurm-job:white-lion:99999",
        )
    )
    for option, payload in (
        (
            "tool-contract",
            encode_workflow_tool_contract(lammps_workflow_tool_contract()),
        ),
        (
            "state-machine",
            encode_workflow_state_machine(lammps_workflow_state_machine()),
        ),
    ):
        path = Path(argv[argv.index(f"--{option}") + 1])
        path.write_bytes(payload)
        argv[argv.index(f"--{option}-sha256") + 1] = digest(payload)
    expected = result(tmp_path / "controller-package")
    observed: dict[str, object] = {}

    def fake_controller(**values):
        observed.update(values)
        return expected

    monkeypatch.setattr(cli, "run_lammps_deterministic_controller", fake_controller)

    assert cli._run(cli.parser().parse_args(argv)) == expected
    assert observed["qualification_unrelated_attempt_id"] == (
        "slurm-job:white-lion:99999"
    )
