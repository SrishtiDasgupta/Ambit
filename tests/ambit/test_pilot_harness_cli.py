from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit import pilot_harness_cli
from src.ambit.pilot_harness_job_coordinator import (
    PilotHarnessJobCoordinatorError,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase
from src.ambit.pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan


def test_coordinate_help_describes_pre_submission_wait_and_full_lifecycle(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        pilot_harness_cli.main(("coordinate-job", "--help"))

    assert stopped.value.code == 0
    output = capsys.readouterr().out
    assert "wait for and coordinate one pilot job through durable completion" in output
    assert "already-submitted" not in output


def test_v02_coordinate_command_loads_invocation_contract_before_lifecycle(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sentinel = SimpleNamespace(evidence_root=Path("/var/lib/ambit/evidence/run-2"))
    invocation = PilotApptainerInvocationPlan(
        "run-2", "a" * 64, 1, "b" * 64, "c" * 64, ("/worker",)
    )
    filesystem = object()
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        pilot_harness_cli,
        "load_trusted_pilot_harness_deployment_plan",
        lambda path, digest: sentinel,
    )
    monkeypatch.setattr(
        pilot_harness_cli,
        "read_pilot_harness_apptainer_invocation_plan",
        lambda plan: invocation,
    )
    monkeypatch.setattr(
        pilot_harness_cli,
        "load_trusted_pilot_filesystem_channel_plan",
        lambda path, digest, plan: filesystem,
    )
    monkeypatch.setattr(
        pilot_harness_cli,
        "run_pilot_harness_lifecycle_v02",
        lambda plan, configuration, declared, filesystem_plan: (
            calls.append((plan, declared, filesystem_plan))
            or SimpleNamespace(phase=PilotHarnessPhase.COMPLETED)
        ),
    )

    status = pilot_harness_cli.main(
        (
            "coordinate-job-v02",
            "--deployment-plan",
            "/var/lib/ambit/run/deployment-plan.json",
            "--deployment-plan-sha256",
            "d" * 64,
            "--filesystem-channel-plan",
            "/var/lib/ambit/run/filesystem-plan.json",
            "--filesystem-channel-plan-sha256",
            "e" * 64,
        )
    )

    assert status == 0
    assert calls == [(sentinel, invocation, filesystem)]
    assert capsys.readouterr().out == "phase=completed\n"


@pytest.mark.parametrize(
    ("phase", "expected_status"),
    (
        (PilotHarnessPhase.COMPLETED, 0),
        (PilotHarnessPhase.NOT_ALLOCATED, 0),
        (PilotHarnessPhase.FAILED, 1),
        (PilotHarnessPhase.TIMED_OUT, 1),
    ),
)
def test_coordinate_job_loads_the_bound_plan_and_reports_terminal_phase(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    phase: PilotHarnessPhase,
    expected_status: int,
) -> None:
    plan_path = Path("/var/lib/ambit/run/deployment-plan.json")
    expected_digest = "a" * 64
    sentinel = SimpleNamespace(evidence_root=Path("/var/lib/ambit/evidence/run-1"))
    loaded: list[tuple[Path, str]] = []
    coordinated: list[object] = []

    def load(path: Path, digest: str) -> object:
        loaded.append((path, digest))
        return sentinel

    def coordinate(plan: object, configuration: object) -> object:
        coordinated.append(plan)
        return type("Result", (), {"phase": phase})()

    monkeypatch.setattr(pilot_harness_cli, "load_trusted_pilot_harness_deployment_plan", load)
    monkeypatch.setattr(pilot_harness_cli, "run_pilot_harness_lifecycle", coordinate)

    status = pilot_harness_cli.main(
        (
            "coordinate-job",
            "--deployment-plan",
            str(plan_path),
            "--deployment-plan-sha256",
            expected_digest,
        )
    )

    assert status == expected_status
    assert loaded == [(plan_path, expected_digest)]
    assert coordinated == [sentinel]
    assert capsys.readouterr().out == f"phase={phase.value}\n"


def test_coordinate_job_reports_bootstrap_failure_without_running(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def reject(_path: Path, _digest: str) -> object:
        raise PilotHarnessJobCoordinatorError("deployment plan is untrusted")

    monkeypatch.setattr(
        pilot_harness_cli,
        "load_trusted_pilot_harness_deployment_plan",
        reject,
    )
    monkeypatch.setattr(
        pilot_harness_cli,
        "run_pilot_harness_lifecycle",
        lambda _plan, _configuration: pytest.fail("coordinator must not run"),
    )

    status = pilot_harness_cli.main(
        (
            "coordinate-job",
            "--deployment-plan",
            "/var/lib/ambit/run/deployment-plan.json",
            "--deployment-plan-sha256",
            "a" * 64,
        )
    )

    assert status == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "ambit-pilot-harness-v01: deployment plan is untrusted\n"
    )
