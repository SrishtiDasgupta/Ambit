from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_distributed_node_service_systemd_linux as lifecycle
from src.ambit.production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeSupervisorLinuxError,
    ProductionDistributedNodeSupervisorUnavailableError,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)
from tests.ambit.test_json_production_distributed_node_service import (
    configuration,
)


def _configuration():
    return replace(
        configuration(),
        service_executable_sha256=hashlib.sha256(b"daemon").hexdigest(),
        systemd_run_sha256=hashlib.sha256(b"systemd-run").hexdigest(),
        systemctl_sha256=hashlib.sha256(b"systemctl").hexdigest(),
    )


def test_starts_one_hardened_transient_service_and_waits_for_socket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    observed = {}
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "_stable_bytes",
        lambda path, trusted_uid, label, require_executable: (
            b"daemon"
            if path == expected.service_executable
            else (
                b"systemd-run"
                if path == expected.systemd_run
                else b"systemctl"
            )
        ),
    )
    monkeypatch.setattr(
        lifecycle,
        "probe_production_distributed_node_supervisor",
        lambda **kwargs: (
            observed.update(probe=kwargs),
            SimpleNamespace(state="waiting"),
        )[1],
    )

    def run(command, **kwargs):
        observed["command"] = command
        observed["runner"] = kwargs
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    result = lifecycle.start_production_distributed_node_systemd_service(
        configuration=expected,
        configuration_path=Path("/run/ambit/node-service.json"),
        configuration_sha256="e" * 64,
        effective_uid=0,
        command_runner=run,
        event_waiter=lambda **kwargs: True,
    )

    assert result.unit_name == "ambit-distributed-job-14300-step-0"
    assert observed["command"] == (
        "/usr/bin/systemd-run",
        "--quiet",
        "--collect",
        "--unit=ambit-distributed-job-14300-step-0",
        "--service-type=exec",
        "--property=User=root",
        "--property=Group=root",
        "--property=UMask=0077",
        "--property=KillMode=mixed",
        "--property=NoNewPrivileges=yes",
        "--",
        "/opt/ambit/distributed-launch-daemon.pyz",
        "supervisor-serve",
        "--configuration",
        "/run/ambit/node-service.json",
        "--configuration-sha256",
        "e" * 64,
    )
    assert observed["runner"]["env"] == {}
    assert observed["probe"]["socket_path"] == Path(
        "/run/ambit/distributed/job_14300/step_0/supervisor.sock"
    )


def test_start_fails_closed_when_authenticated_socket_never_appears(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    ticks = iter((0.0, 31.0))
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "_stable_bytes",
        lambda path, trusted_uid, label, require_executable: (
            b"daemon"
            if path == expected.service_executable
            else (
                b"systemd-run"
                if path == expected.systemd_run
                else b"systemctl"
            )
        ),
    )
    monkeypatch.setattr(
        lifecycle,
        "probe_production_distributed_node_supervisor",
        lambda **_: (_ for _ in ()).throw(
            ProductionDistributedNodeSupervisorLinuxError("absent")
        ),
    )
    with pytest.raises(
        lifecycle.ProductionDistributedNodeServiceSystemdLinuxError,
        match="did not become ready",
    ):
        lifecycle.start_production_distributed_node_systemd_service(
            configuration=expected,
            configuration_path=Path("/run/ambit/node-service.json"),
            configuration_sha256="e" * 64,
            effective_uid=0,
            command_runner=lambda *args, **kwargs: SimpleNamespace(returncode=0),
            clock=lambda: next(ticks),
            event_waiter=lambda **_: False,
        )


def test_start_retries_only_transient_authenticated_probe_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    probes = []
    waits = []
    ticks = iter((10.0, 10.0, 10.0, 10.05))
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "_stable_bytes",
        lambda path, trusted_uid, label, require_executable: (
            b"daemon"
            if path == expected.service_executable
            else (
                b"systemd-run"
                if path == expected.systemd_run
                else b"systemctl"
            )
        ),
    )

    def probe(**kwargs):
        probes.append(kwargs)
        if len(probes) == 1:
            raise ProductionDistributedNodeSupervisorUnavailableError(
                "supervisor request failed"
            )
        return SimpleNamespace(state="waiting")

    monkeypatch.setattr(
        lifecycle,
        "probe_production_distributed_node_supervisor",
        probe,
    )

    result = lifecycle.start_production_distributed_node_systemd_service(
        configuration=expected,
        configuration_path=Path("/run/ambit/node-service.json"),
        configuration_sha256="e" * 64,
        effective_uid=0,
        command_runner=lambda *args, **kwargs: SimpleNamespace(returncode=0),
        clock=lambda: next(ticks),
        event_waiter=lambda **_: True,
        probe_retry_waiter=waits.append,
    )

    assert result.job_id == expected.job_id
    assert len(probes) == 2
    assert probes[0]["timeout_seconds"] == expected.request_timeout_seconds
    assert probes[1]["timeout_seconds"] < expected.request_timeout_seconds
    assert waits == [0.05]


def test_start_does_not_retry_semantic_probe_disagreement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    commands = []
    waits = []
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "_stable_bytes",
        lambda path, trusted_uid, label, require_executable: (
            b"daemon"
            if path == expected.service_executable
            else (
                b"systemd-run"
                if path == expected.systemd_run
                else b"systemctl"
            )
        ),
    )
    monkeypatch.setattr(
        lifecycle,
        "probe_production_distributed_node_supervisor",
        lambda **_: (_ for _ in ()).throw(
            ProductionDistributedNodeSupervisorLinuxError(
                "supervisor status disagrees with the requested lifecycle"
            )
        ),
    )

    def run(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    with pytest.raises(
        lifecycle.ProductionDistributedNodeServiceSystemdLinuxError,
        match="authenticated probe is invalid",
    ):
        lifecycle.start_production_distributed_node_systemd_service(
            configuration=expected,
            configuration_path=Path("/run/ambit/node-service.json"),
            configuration_sha256="e" * 64,
            effective_uid=0,
            command_runner=run,
            event_waiter=lambda **_: True,
            probe_retry_waiter=waits.append,
        )

    assert waits == []
    assert commands[-1] == (
        "/usr/bin/systemctl",
        "stop",
        "ambit-distributed-job-14300-step-0",
    )


def test_start_stops_service_when_transient_probe_deadline_expires(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    commands = []
    waits = []
    ticks = iter((10.0, 10.0, 40.0))
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "_stable_bytes",
        lambda path, trusted_uid, label, require_executable: (
            b"daemon"
            if path == expected.service_executable
            else (
                b"systemd-run"
                if path == expected.systemd_run
                else b"systemctl"
            )
        ),
    )
    monkeypatch.setattr(
        lifecycle,
        "probe_production_distributed_node_supervisor",
        lambda **_: (_ for _ in ()).throw(
            ProductionDistributedNodeSupervisorUnavailableError(
                "supervisor request failed"
            )
        ),
    )

    def run(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    with pytest.raises(
        lifecycle.ProductionDistributedNodeServiceSystemdLinuxError,
        match="transient request deadline expired",
    ):
        lifecycle.start_production_distributed_node_systemd_service(
            configuration=expected,
            configuration_path=Path("/run/ambit/node-service.json"),
            configuration_sha256="e" * 64,
            effective_uid=0,
            command_runner=run,
            clock=lambda: next(ticks),
            event_waiter=lambda **_: True,
            probe_retry_waiter=waits.append,
        )

    assert waits == []
    assert commands[-1] == (
        "/usr/bin/systemctl",
        "stop",
        "ambit-distributed-job-14300-step-0",
    )


def test_finalization_returns_only_exact_terminal_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = _configuration()
    terminal = ProductionNodeCaptureTerminal(
        run_id=expected.run_id,
        job_id=expected.job_id,
        node_name=expected.node_name,
        boot_id="11111111-1111-4111-8111-111111111111",
        evidence_manifest_sha256="1" * 64,
        sensor_bundle_outcome_sha256="2" * 64,
        qualified=True,
        failure_codes=(),
        finished_at_utc=datetime(2026, 10, 27, tzinfo=timezone.utc),
    )
    observed = {}
    monkeypatch.setattr(
        lifecycle.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        lifecycle,
        "request_production_distributed_node_supervisor",
        lambda **kwargs: (observed.update(kwargs), terminal)[1],
    )

    assert lifecycle.finalize_production_distributed_node_systemd_service(
        configuration=expected, effective_uid=0
    ) == terminal
    assert observed["action"] == "finalize"
    assert observed["expected_job_id"] == 14300
