from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.lammps_agent_controller_cli as cli
from src.ambit.lammps_agent_controller import (
    LammpsAgentControllerDisposition,
    LammpsAgentControllerResult,
)
from src.ambit.lammps_agent_controller_package import (
    LammpsAgentControllerPackage,
)
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


MODEL_ID = "02 - Qwen3.8-Flash-Next-NVFP4, general purpose large model"
SAMPLING = b'{"max_tokens":2048,"temperature":0.0,"top_p":1.0}\n'


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source(tmp_path: Path, name: str, payload: bytes) -> tuple[str, str]:
    path = tmp_path / name
    path.write_bytes(payload)
    return str(path), digest(payload)


def arguments(tmp_path: Path) -> list[str]:
    secret = tmp_path / "blablador.key"
    secret.write_text("secret-test-key\n", encoding="ascii")
    secret.chmod(0o600)
    values: list[str] = [
        "run",
        "lammps-agent-qualification-001",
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
        "--model-id",
        MODEL_ID,
        "--api-key-file",
        str(secret),
    ]
    payloads = {
        "tool-contract": encode_workflow_tool_contract(
            lammps_workflow_tool_contract()
        ),
        "state-machine": encode_workflow_state_machine(
            lammps_workflow_state_machine()
        ),
        "sampling-parameters": SAMPLING,
    }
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
        ("sampling-parameters", "sampling-parameters.json"),
        ("tool-contract", "tool-contract.json"),
        ("state-machine", "state-machine.json"),
    ):
        payload = payloads.get(option, f"{name}\n".encode())
        path, sha256 = source(tmp_path, name, payload)
        values.extend((f"--{option}", path, f"--{option}-sha256", sha256))
    return values


def package(destination: Path) -> LammpsAgentControllerPackage:
    controller = LammpsAgentControllerResult(
        run_id="lammps-agent-qualification-001",
        disposition=LammpsAgentControllerDisposition.SUCCEEDED,
        reason="controller-succeeded",
        final_stage=WorkflowStageV02.TERMINAL_SUCCESS,
        total_calls=7,
        submission_count=1,
        retry_count=0,
        input_tokens=700,
        output_tokens=140,
        turns=(),
    )
    return LammpsAgentControllerPackage(
        destination=destination,
        controller=controller,
        model_configuration=cli.LammpsAgentModelConfiguration(
            provider="blablador",
            model_id=MODEL_ID,
            sampling_parameters=SAMPLING,
        ),
        manifest_sha256="a" * 64,
    )


def test_run_reports_created_and_replayed_package_without_secret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = arguments(tmp_path)
    expected = package(tmp_path / "controller-package")
    monkeypatch.setattr(cli, "_run", lambda arguments: expected)
    monkeypatch.setattr(
        cli, "verify_lammps_agent_controller_package", lambda path: expected
    )

    assert cli.main(argv) == 0
    output = capsys.readouterr().out
    report = json.loads(output)

    assert report["verification"] == "pass"
    assert report["model_id"] == MODEL_ID
    assert report["input_tokens"] == 700
    assert report["model_failure_reason_code"] is None
    assert report["model_failure_provider_attempt_count"] == 0
    assert "secret-test-key" not in output
    assert "--api-key API_KEY" not in cli.parser().format_help()


def test_verify_reports_replayed_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    expected = package(tmp_path / "controller-package")
    monkeypatch.setattr(
        cli, "verify_lammps_agent_controller_package", lambda path: expected
    )

    assert cli.main(["verify", str(expected.destination)]) == 0
    assert json.loads(capsys.readouterr().out)["verification"] == "pass"


@pytest.mark.parametrize("mode", (0o644, 0o440, 0o004))
def test_run_rejects_insecure_api_key_permissions(
    tmp_path: Path,
    mode: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = arguments(tmp_path)
    key = Path(argv[argv.index("--api-key-file") + 1])
    key.chmod(mode)

    assert cli.main(argv) == 65
    assert "API key file is unavailable or unsafe" in capsys.readouterr().err


def test_run_rejects_a_changed_declared_sampling_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = arguments(tmp_path)
    argv[argv.index("--sampling-parameters-sha256") + 1] = "0" * 64

    assert cli.main(argv) == 65
    assert "sampling parameters source disagrees" in capsys.readouterr().err


@pytest.mark.parametrize('excluded', [(), ('white-lion-node-small', 'white-lion-node1', 'white-lion-node2', 'white-lion-node3')])
def test_run_wires_agent_identity_secret_and_exact_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, excluded
) -> None:
    argv = arguments(tmp_path)
    expected = package(tmp_path / "controller-package")
    observed: dict[str, object] = {}

    class Transport:
        def __init__(self, *, api_key: str, timeout_seconds: int) -> None:
            observed["api_key"] = api_key
            observed["http_timeout_seconds"] = timeout_seconds

        def complete(self, payload, configuration):
            raise AssertionError("the package runner is mocked")

    class Model:
        def __init__(self, transport) -> None:
            observed["transport"] = transport

        def decide(self, request):
            raise AssertionError("the package runner is mocked")

    def fake_run(**values):
        observed.update(values)
        return expected

    monkeypatch.setattr(cli, "LammpsBlabladorTransport", Transport)
    monkeypatch.setattr(cli, "CanonicalLammpsAgentModel", Model)
    monkeypatch.setattr(cli, "run_lammps_agent_controller_package", fake_run)

    argv.extend(["--min-nodes", "2"])
    for node in excluded:
        argv.extend(['--exclude-node', node])
    created = cli._run(cli.parser().parse_args(argv))

    assert created == expected
    assert observed["api_key"] == "secret-test-key"
    assert observed["model_configuration"].model_id == MODEL_ID
    assert observed["model_configuration"].sampling_parameters == SAMPLING
    harness = observed["harness"]
    scheduler_configuration = harness._backend._scheduler._configuration
    assert scheduler_configuration.excluded_nodes == excluded
    assert not hasattr(harness._backend._scheduler, "_durable_observation")
    assert scheduler_configuration.decision_source_type is (
        DecisionSourceType.LLM_RESPONSE
    )
    assert scheduler_configuration.decision_source_identity == (
        f"blablador:{MODEL_ID}"
    )
    assert harness.facts.resources.min_nodes == 2
    assert harness.facts.resources.memory_per_node_mib == 1024
    assert harness.facts.resources.nodes == 4
    assert harness.facts.resources.mpi_ranks == 8
    assert not hasattr(scheduler_configuration, "initial_nodes")
    assert not hasattr(scheduler_configuration, "initial_mpi_ranks")
    assert not hasattr(scheduler_configuration, "admission_socket_path")


def test_run_wires_qualification_only_decision_checkpoint_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = arguments(tmp_path) + [
        "--qualification-kill-after-decision-checkpoint-sequence",
        "2",
    ]
    expected = package(tmp_path / "controller-package")
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        cli,
        "LammpsBlabladorTransport",
        lambda **values: object(),
    )
    monkeypatch.setattr(
        cli,
        "CanonicalLammpsAgentModel",
        lambda transport: object(),
    )

    def fake_run(**values):
        observed.update(values)
        return expected

    monkeypatch.setattr(cli, "run_lammps_agent_controller_package", fake_run)

    assert cli._run(cli.parser().parse_args(argv)) == expected
    assert (
        observed["qualification_kill_after_decision_checkpoint_sequence"] == 2
    )

