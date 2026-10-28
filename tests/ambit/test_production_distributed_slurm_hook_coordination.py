from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_distributed_slurm_hook_coordination as coordination
from src.ambit.schemas.production_distributed_launch_configuration import (
    ProductionDistributedLaunchNodeConfiguration,
)


def _configuration() -> ProductionDistributedLaunchNodeConfiguration:
    return ProductionDistributedLaunchNodeConfiguration(
        run_id="hook-coordinate-001", job_id=14248, step_number=0,
        node_name="white-lion-node3", coordinator_address="10.0.0.1",
        coordinator_port=49491,
        coordinator_server_hostname="ambit-coordinator",
        certificate="/etc/ambit/node3.pem", certificate_sha256="1" * 64,
        private_key="/etc/ambit/node3.key", private_key_sha256="2" * 64,
        certificate_authority="/etc/ambit/ca.pem",
        certificate_authority_sha256="3" * 64,
        coordinator_certificate="/etc/ambit/coordinator.pem",
        coordinator_certificate_sha256="4" * 64,
        transport_implementation="/opt/ambit/launch.pyz",
        transport_implementation_sha256="5" * 64,
        readiness_timeout_seconds=30,
        authorization_timeout_seconds=60,
    )


def test_post_fork_bridge_publishes_before_exact_node_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    observed = {}
    marker = object()
    monkeypatch.setattr(
        coordination,
        "production_slurm_hook_spool",
        lambda **_: SimpleNamespace(
            step=Path("/run/ambit/job_14248/step_0")
        ),
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_node_launch_configuration",
        lambda **_: _configuration(),
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_hook_plan",
        lambda **_: (SimpleNamespace(
            run_id="hook-coordinate-001", job_id=14248,
            expected_nodes=("white-lion-node3",),
        ), "a" * 64),
    )
    monkeypatch.setattr(
        coordination, "write_production_distributed_launch_timing",
        lambda path, value: observed.update(timing=(path, value)) or "f" * 64,
    )
    monkeypatch.setattr(
        coordination.os, "uname",
        lambda: SimpleNamespace(nodename="white-lion-node3"),
    )
    monkeypatch.setattr(
        coordination, "publish_production_slurm_post_fork",
        lambda **kwargs: events.append(("published", kwargs)),
    )
    monkeypatch.setattr(
        coordination,
        "activate_production_distributed_node_supervisor",
        lambda **kwargs: (
            events.append(("activated", kwargs)), SimpleNamespace()
        )[1],
    )
    monkeypatch.setattr(
        coordination, "run_production_distributed_readiness_node_daemon",
        lambda **kwargs: events.append(("readiness", kwargs)),
    )
    monkeypatch.setattr(
        coordination, "run_production_distributed_launch_node_daemon",
        lambda **kwargs: (
            events.append(("coordinated", kwargs)),
            observed.update(kwargs), marker,
        )[2],
    )
    result = coordination.coordinate_production_slurm_post_fork(
        coordination_root=Path("/run/ambit"), job_id=14248,
        step_number=0, local_task_id=0, task_pid=900,
        effective_uid=0,
    )
    assert result is marker
    assert [event[0] for event in events] == [
        "published", "activated", "readiness", "coordinated"
    ]
    activation = events[1][1]
    assert activation["socket_path"] == Path(
        "/run/ambit/job_14248/step_0/supervisor.sock"
    )
    assert activation["activation"].local_task_id == 0
    assert activation["activation"].task_pid == 900
    assert events[2][1]["outcome"] is not None
    assert observed["node_name"] == "white-lion-node3"
    assert observed["certificate_sha256"] == "1" * 64
    assert observed["coordinator_certificate_sha256"] == "4" * 64
    assert observed["transport_implementation_sha256"] == "5" * 64
    timing_path, timing = observed["timing"]
    assert timing_path.name == "node-timing.white-lion-node3.json"
    assert timing.disposition == "authorized"
    assert timing.readiness_timeout_seconds == 30
    assert timing.authorization_timeout_seconds == 60
    assert 0 < activation["timeout_seconds"] <= 30
    assert 0 < events[2][1]["timeout_seconds"] <= 30


def test_post_fork_bridge_refuses_node_name_substitution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        coordination, "production_slurm_hook_spool", lambda **_: object()
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_node_launch_configuration",
        lambda **_: _configuration(),
    )
    monkeypatch.setattr(
        coordination.os, "uname",
        lambda: SimpleNamespace(nodename="white-lion-node4"),
    )
    with pytest.raises(
        coordination.ProductionDistributedSlurmHookCoordinationError,
        match="executing host",
    ):
        coordination.coordinate_production_slurm_post_fork(
            coordination_root=Path("/run/ambit"), job_id=14248,
            step_number=0, local_task_id=0, task_pid=900,
            effective_uid=0,
        )


def test_post_fork_bridge_reports_retained_activation_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spool = SimpleNamespace(
        step=Path("/run/ambit/job_14248/step_0")
    )
    failure = object()
    observed = {}
    monkeypatch.setattr(
        coordination, "production_slurm_hook_spool", lambda **_: spool
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_node_launch_configuration",
        lambda **_: _configuration(),
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_hook_plan",
        lambda **_: (SimpleNamespace(
            run_id="hook-coordinate-001", job_id=14248,
            expected_nodes=("white-lion-node3",),
        ), "a" * 64),
    )
    monkeypatch.setattr(
        coordination, "write_production_distributed_launch_timing",
        lambda path, value: observed.update(timing=(path, value)) or "f" * 64,
    )
    monkeypatch.setattr(
        coordination.os, "uname",
        lambda: SimpleNamespace(nodename="white-lion-node3"),
    )
    monkeypatch.setattr(
        coordination, "publish_production_slurm_post_fork", lambda **_: None
    )
    monkeypatch.setattr(
        coordination, "activate_production_distributed_node_supervisor",
        lambda **_: (_ for _ in ()).throw(
            coordination.ProductionDistributedNodeSupervisorLinuxError(
                "activation failed"
            )
        ),
    )
    monkeypatch.setattr(
        coordination, "load_production_slurm_node_capture_failure",
        lambda **_: failure,
    )
    monkeypatch.setattr(
        coordination, "run_production_distributed_readiness_node_daemon",
        lambda **kwargs: (
            observed.update(kwargs),
            (_ for _ in ()).throw(RuntimeError("readiness aborted")),
        )[1],
    )
    monkeypatch.setattr(
        coordination, "run_production_distributed_launch_node_daemon",
        lambda **_: pytest.fail("launch phase must not run"),
    )

    with pytest.raises(
        coordination.ProductionDistributedSlurmHookCoordinationError,
        match="readiness was not authorized",
    ):
        coordination.coordinate_production_slurm_post_fork(
            coordination_root=Path("/run/ambit"),
            job_id=14248,
            step_number=0,
            local_task_id=0,
            task_pid=900,
            effective_uid=0,
        )
    assert observed["outcome"] is failure
    assert observed["timing"][1].disposition == "failed"
    assert observed["timing"][1].terminal_stage == "readiness"
