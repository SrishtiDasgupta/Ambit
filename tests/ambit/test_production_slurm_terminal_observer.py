from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.production_slurm_terminal_handoff import (
    materialize_production_slurm_terminal_handoff,
)
from src.ambit.production_slurm_terminal_observer import (
    ProductionSlurmTerminalObserverConfiguration,
    ProductionSlurmTerminalObserverError,
    observe_production_slurm_terminal,
    verify_production_slurm_terminal_observer_package,
)
from src.ambit.production_slurm_terminal_observer_cli import main as observer_main
from src.ambit.schemas.slurm_reconciliation import SlurmReconciliationDisposition
from src.ambit.slurm_snapshot_collector import SlurmCommandResult

from .test_production_slurm_terminal_handoff import prepared
from .test_production_workload_release_coordinator import NOW
from .test_slurm_snapshot_normalizer import (
    accounting_step,
    encode,
    exit_value,
    meta,
    scontrol_job_payload,
)


class Clock:
    def __init__(self) -> None:
        self.value = NOW + timedelta(seconds=20)

    def __call__(self):
        value = self.value
        self.value += timedelta(microseconds=1)
        return value


class Runner:
    def __init__(
        self,
        job_id: int,
        states: tuple[str, ...],
        *,
        final_job_empty: bool = False,
        substitute_after_accounting: Path | None = None,
    ) -> None:
        self.job_id = job_id
        self.states = list(states)
        self.final_job_empty = final_job_empty
        self.substitute_after_accounting = substitute_after_accounting
        self.accounting_calls = 0

    def __call__(self, argv: tuple[str, ...], timeout_seconds: int):
        assert timeout_seconds == 10
        if "sacct" in argv[0]:
            state = self.states[min(self.accounting_calls, len(self.states) - 1)]
            self.accounting_calls += 1
            if self.substitute_after_accounting is not None:
                self.substitute_after_accounting.write_bytes(b"substituted\n")
            steps = [
                accounting_step(f"{self.job_id}.batch", "batch"),
                accounting_step(
                    f"{self.job_id}.0", "ambit-production-gate-v01"
                ),
            ]
            for step in steps:
                step["state"] = [state]
            payload = {
                "meta": meta("sacct"),
                "jobs": [
                    {
                        "cluster": "white-lion",
                        "job_id": self.job_id,
                        "name": "ambit-identity-pilot",
                        "state": {"current": [state], "reason": "None"},
                        "partition": "batch",
                        "nodes": "white-lion-node3",
                        "allocation_nodes": 1,
                        "time": {
                            "submission": 1791108470,
                            "start": 1791108471,
                            "end": 1791108491,
                        },
                        "exit_code": exit_value(),
                        "steps": steps,
                    }
                ],
                "errors": [],
                "warnings": [],
            }
        else:
            payload = scontrol_job_payload()
            if self.final_job_empty:
                payload["jobs"] = []
            else:
                payload["jobs"][0]["job_id"] = self.job_id  # type: ignore[index]
                payload["jobs"][0]["job_state"] = ["COMPLETED"]  # type: ignore[index]
        return SlurmCommandResult(0, encode(payload), b"")


def configuration(tmp_path: Path, *, attempts: int = 3):
    context, _, _, workload, compatibility = prepared(tmp_path)
    handoff_path = tmp_path / "terminal" / "slurm-terminal-handoff.json"
    materialize_production_slurm_terminal_handoff(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        destination=handoff_path,
        clock=lambda: workload.observed_at_utc + timedelta(seconds=1),
    )
    sacct = tmp_path / "bin" / "sacct"
    sacct.write_bytes(b"sacct-test-binary\n")
    sacct.chmod(0o700)
    scontrol = tmp_path / "bin" / "scontrol"
    return context, ProductionSlurmTerminalObserverConfiguration(
        coordination_root=tmp_path,
        compatibility_manifest_path=compatibility,
        workload_observation_relative_path="terminal/workload-execution.json",
        handoff_relative_path="terminal/slurm-terminal-handoff.json",
        destination=tmp_path.parent / f"{tmp_path.name}-observed",
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        sacct_path=sacct,
        sacct_sha256=hashlib.sha256(sacct.read_bytes()).hexdigest(),
        cluster_name="white-lion",
        slurm_version="slurm 25.05.3",
        collector_host="white-lion-login",
        command_timeout_seconds=10,
        maximum_accounting_attempts=attempts,
        retry_interval_seconds=0.01,
    )


def test_observer_retains_attempts_and_replays_terminal_package(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    sleeps: list[float] = []

    result = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("RUNNING", "COMPLETED")),
        clock=Clock(),
        sleeper=sleeps.append,
    )

    assert result.accounting_attempts == 2
    assert result.reconciliation_disposition is SlurmReconciliationDisposition.CONSISTENT
    assert sleeps == [0.01]
    assert tuple(sorted(path.name for path in result.directory.joinpath(
        "attempts", "raw"
    ).iterdir())) == (
        "final-accounting-000001",
        "final-accounting-000002",
    )
    assert verify_production_slurm_terminal_observer_package(
        result.directory
    ) == result


def test_observer_exhaustion_retains_every_attempt_in_partial(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path, attempts=2)

    with pytest.raises(
        ProductionSlurmTerminalObserverError,
        match="terminal Slurm accounting was not observed",
    ):
        observe_production_slurm_terminal(
            configuration=config,
            runner=Runner(context.ready.subject.job_id, ("RUNNING",)),
            clock=Clock(),
            sleeper=lambda _: None,
        )

    partial = config.destination.with_name(f"{config.destination.name}.partial")
    assert tuple(sorted(path.name for path in partial.joinpath(
        "attempts", "raw"
    ).iterdir())) == (
        "final-accounting-000001",
        "final-accounting-000002",
    )
    assert b"terminal-accounting-not-observed" in partial.joinpath(
        "failure.json"
    ).read_bytes()
    assert not config.destination.exists()


def test_observer_package_rejects_post_publication_substitution(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    result = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("COMPLETED",)),
        clock=Clock(),
        sleeper=lambda _: None,
    )
    target = result.directory / "channel-outcome.json"
    target.write_bytes(target.read_bytes() + b"substitution")

    with pytest.raises(ProductionSlurmTerminalObserverError, match="manifest"):
        verify_production_slurm_terminal_observer_package(result.directory)


def test_observer_accepts_verified_empty_final_controller_snapshot(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    result = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(
            context.ready.subject.job_id,
            ("COMPLETED",),
            final_job_empty=True,
        ),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    assert result.reconciliation_disposition is SlurmReconciliationDisposition.CONSISTENT
    assert verify_production_slurm_terminal_observer_package(
        result.directory
    ) == result


def test_cli_independently_verifies_existing_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    context, config = configuration(tmp_path)
    result = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("COMPLETED",)),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    assert observer_main(("verify", str(result.directory))) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["verification"] == "pass"
    assert report["run_id"] == result.run_id
    assert report["manifest_sha256"] == result.manifest_sha256


def test_observer_rejects_slurm_executable_substitution(tmp_path: Path) -> None:
    context, config = configuration(tmp_path)

    with pytest.raises(
        ProductionSlurmTerminalObserverError,
        match="executable changed",
    ):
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

    assert not config.destination.exists()
