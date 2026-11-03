from __future__ import annotations

import json
from types import SimpleNamespace

import src.ambit.production_distributed_launch_daemon_linux_cli as cli
from src.ambit.schemas.sensor_bundle import SensorChannel


SHARED = [
    "--coordination-root", "/run/ambit",
    "--job-id", "14247",
    "--step-number", "0",
    "--certificate", "/etc/ambit/local.pem",
    "--certificate-sha256", "b" * 64,
    "--private-key", "/etc/ambit/local.key",
    "--private-key-sha256", "c" * 64,
    "--certificate-authority", "/etc/ambit/ca.pem",
    "--certificate-authority-sha256", "e" * 64,
    "--transport-implementation", "/opt/ambit/launch.pyz",
    "--transport-implementation-sha256", "a" * 64,
    "--readiness-timeout-seconds", "30",
    "--authorization-timeout-seconds", "60",
]


def test_configure_plan_cli_freezes_exact_allocation(
    tmp_path, capsys,
) -> None:
    destination = tmp_path / "plan.json"
    arguments = [
        "configure-plan", str(destination),
        "--run-id", "distributed-lammps-001",
        "--nonce", "a" * 64,
        "--cluster-name", "white-lion",
        "--job-id", "14247",
        "--expected-node", "white-lion-node3",
        "--release-sha256", "b" * 64,
        "--compatibility-manifest-sha256", "c" * 64,
        "--sensor-bundle-plan-sha256", "d" * 64,
        "--created-at-utc", "2026-10-28T12:00:00Z",
    ]
    scopes = (
        "process-lifecycle=target-and-descendants",
        "filesystem=target-and-descendants",
        "network-service=exact-cgroup",
        "credential-context=node-snapshot",
        "slurm=allocation",
        "apptainer=invocation",
        "device-accelerator=resource-conditional",
    )
    for scope in scopes:
        arguments.extend(("--channel-scope", scope))

    assert cli.main(arguments) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "distributed-plan-configured"
    assert report["expected_nodes"] == ["white-lion-node3"]
    assert report["plan_sha256"] == cli.hashlib.sha256(
        destination.read_bytes()
    ).hexdigest()


def test_prepare_admission_cli_publishes_only_the_exact_spool(
    monkeypatch, capsys,
) -> None:
    observed = {}
    monkeypatch.setattr(
        cli,
        "prepare_production_slurm_hook_spool",
        lambda **kwargs: (
            observed.update(kwargs),
            SimpleNamespace(
                step=cli.Path("/run/ambit/distributed-launch/job_14247/step_0")
            ),
            "a" * 64,
        )[1:],
    )
    assert cli.main([
        "prepare-admission",
        "--coordination-root", "/run/ambit/distributed-launch",
        "--job-id", "14247",
        "--step-number", "0",
        "--plan", "/var/lib/ambit/distributed-plan.json",
        "--plan-sha256", "a" * 64,
    ]) == 0
    assert observed == {
        "coordination_root": cli.Path("/run/ambit/distributed-launch"),
        "job_id": 14247,
        "step_number": 0,
        "plan_path": cli.Path("/var/lib/ambit/distributed-plan.json"),
        "plan_sha256": "a" * 64,
    }
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "step-admission-prepared"
    assert report["step_id"] == "14247.0"


def test_supervisor_actions_request_exact_lifecycle(monkeypatch, capsys) -> None:
    observed = []

    def request(**kwargs):
        observed.append(kwargs)
        return SimpleNamespace(
            run_id="distributed-launch-001",
            job_id=14247,
            node_name="white-lion-node3",
        )

    monkeypatch.setattr(
        cli, "request_production_distributed_node_supervisor", request
    )
    shared = [
        "--socket", "/run/ambit/distributed-launch/job_14247.sock",
        "--run-id", "distributed-launch-001",
        "--job-id", "14247",
        "--node-name", "white-lion-node3",
    ]
    assert cli.main(["supervisor-status", *shared]) == 0
    assert observed[-1]["action"] == "status"
    assert "node-supervisor-ready" in capsys.readouterr().out
    assert cli.main(["supervisor-finalize", *shared]) == 0
    assert observed[-1]["action"] == "finalize"
    assert "node-supervisor-finalized" in capsys.readouterr().out


def test_supervisor_probe_and_activation_are_exact(monkeypatch, capsys) -> None:
    observed = {}
    monkeypatch.setattr(
        cli,
        "probe_production_distributed_node_supervisor",
        lambda **kwargs: (
            observed.update(probe=kwargs),
            SimpleNamespace(
                run_id="distributed-launch-001",
                job_id=14247,
                node_name="white-lion-node3",
                state="waiting",
            ),
        )[1],
    )
    monkeypatch.setattr(
        cli,
        "activate_production_distributed_node_supervisor",
        lambda **kwargs: (
            observed.update(activate=kwargs),
            SimpleNamespace(
                run_id="distributed-launch-001",
                job_id=14247,
                node_name="white-lion-node3",
            ),
        )[1],
    )
    shared = [
        "--socket", "/run/ambit/distributed-launch/job_14247.sock",
        "--run-id", "distributed-launch-001",
        "--job-id", "14247",
        "--node-name", "white-lion-node3",
    ]
    assert cli.main(["supervisor-probe", *shared]) == 0
    probe_report = json.loads(capsys.readouterr().out)
    assert probe_report["state"] == "waiting"

    assert cli.main([
        "supervisor-activate", *shared,
        "--step-number", "0",
        "--local-task-id", "0",
        "--task-pid", "900",
    ]) == 0
    activation = observed["activate"]["activation"]
    assert activation.job_id == 14247
    assert activation.step_number == 0
    assert activation.local_task_id == 0
    assert activation.task_pid == 900
    assert "node-supervisor-activated" in capsys.readouterr().out


def test_supervisor_serve_loads_exact_configuration_and_runs_foreground(
    monkeypatch, capsys,
) -> None:
    expected = object()
    observed = {}
    monkeypatch.setattr(
        cli,
        "load_production_distributed_node_service_configuration",
        lambda **kwargs: (observed.update(load=kwargs), expected)[1],
    )
    monkeypatch.setattr(
        cli,
        "run_production_distributed_node_service",
        lambda **kwargs: (
            observed.update(run=kwargs),
            SimpleNamespace(
                run_id="distributed-service-001",
                job_id=14300,
                node_name="white-lion-node3",
                qualified=True,
            ),
        )[1],
    )
    assert cli.main([
        "supervisor-serve",
        "--configuration", "/run/ambit/node-service.json",
        "--configuration-sha256", "a" * 64,
    ]) == 0
    assert observed["load"] == {
        "path": cli.Path("/run/ambit/node-service.json"),
        "expected_sha256": "a" * 64,
    }
    assert observed["run"] == {"configuration": expected}
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "node-supervisor-service-finalized"
    assert report["qualified"] is True


def test_systemd_lifecycle_actions_use_canonical_configuration(
    monkeypatch, capsys,
) -> None:
    configuration = object()
    observed = {}
    monkeypatch.setattr(
        cli,
        "load_and_hash_production_distributed_node_service_configuration",
        lambda **kwargs: (
            observed.update(load=kwargs), configuration, "b" * 64
        )[1:],
    )
    monkeypatch.setattr(
        cli,
        "start_production_distributed_node_systemd_service",
        lambda **kwargs: (
            observed.update(start=kwargs),
            SimpleNamespace(
                run_id="distributed-service-001", job_id=14300,
                step_number=0, node_name="white-lion-node3",
                unit_name="ambit-distributed-job-14300-step-0",
            ),
        )[1],
    )
    monkeypatch.setattr(
        cli,
        "finalize_production_distributed_node_systemd_service",
        lambda **kwargs: (
            observed.update(finalize=kwargs),
            SimpleNamespace(
                run_id="distributed-service-001", job_id=14300,
                node_name="white-lion-node3", qualified=True,
            ),
        )[1],
    )
    arguments = [
        "--configuration", "/run/ambit/job_14300/step_0/node-service.json"
    ]
    assert cli.main(["supervisor-systemd-start", *arguments]) == 0
    assert observed["start"]["configuration"] is configuration
    assert observed["start"]["configuration_sha256"] == "b" * 64
    assert "node-supervisor-systemd-started" in capsys.readouterr().out
    assert cli.main(["supervisor-systemd-finalize", *arguments]) == 0
    assert observed["finalize"] == {"configuration": configuration}
    assert "node-supervisor-systemd-finalized" in capsys.readouterr().out


def test_configure_service_materializes_complete_ordered_runtime(
    monkeypatch, capsys,
) -> None:
    observed = {}
    monkeypatch.setattr(
        cli,
        "materialize_production_distributed_node_service_configuration",
        lambda **kwargs: (
            observed.update(kwargs),
            cli.Path("/run/ambit/job_14300/step_0/node-service.json"),
            "f" * 64,
        )[1:],
    )
    paths = [
        "service-executable", "systemd-run", "systemctl",
        "activation-implementation", "runtime-coordination-root",
        "cgroup-root", "cgroup-probe", "runtime-identity",
        "process-collector", "process-bpf", "filesystem-collector",
        "filesystem-bpf", "network-lifecycle-collector",
        "network-lifecycle-bpf", "network-connect-collector",
        "network-connect-bpf", "network-dns-collector",
        "network-dns-bpf", "seal-destination",
    ]
    arguments = [
        "configure-service",
        "--run-id", "distributed-service-001",
        "--coordination-root", "/run/ambit",
        "--job-id", "14300",
        "--step-number", "0",
        "--node-name", "white-lion-node3",
        "--cluster-name", "white-lion",
        "--plan-sha256", "a" * 64,
        "--service-executable-sha256", "b" * 64,
        "--systemd-run-sha256", "c" * 64,
        "--systemctl-sha256", "d" * 64,
        "--activation-implementation-sha256", "e" * 64,
        "--dns-server-port", "53",
        "--expected-local-task-count", "2",
    ]
    for name in paths:
        arguments.extend((f"--{name}", f"/opt/ambit/{name}"))
    for channel in SensorChannel:
        arguments.extend((
            "--channel-precondition",
            f"{channel.value}=/opt/ambit/preconditions/{channel.value}.json",
        ))

    assert cli.main(arguments) == 0
    configuration = observed["configuration"]
    assert configuration.run_id == "distributed-service-001"
    assert configuration.runtime.cluster_name == "white-lion"
    assert configuration.expected_local_task_count == 2
    assert tuple(
        channel for channel, _ in configuration.channel_preconditions
    ) == tuple(SensorChannel)
    report = json.loads(capsys.readouterr().out)
    assert report["configuration_sha256"] == "f" * 64
    assert report["disposition"] == "node-supervisor-service-configured"


def test_coordinator_cli_preserves_explicit_node_certificate_map(
    monkeypatch, capsys,
) -> None:
    observed = {}
    result = SimpleNamespace(
        delivered_nodes=("white-lion-node3",),
        timing_sha256="c" * 64,
        readiness=SimpleNamespace(
            delivered_nodes=("white-lion-node3",),
        ),
        authorization=SimpleNamespace(
            network_admission=SimpleNamespace(
                registration_set_sha256="b" * 64
            )
        ),
    )
    monkeypatch.setattr(
        cli, "run_production_distributed_launch_coordinator_daemon",
        lambda **kwargs: (observed.update(kwargs), result)[1],
    )
    assert cli.main([
        "coordinator", *SHARED,
        "--bind-address", "10.0.0.1", "--port", "49491",
        "--timing-destination", "/var/lib/ambit/timing.json",
        "--node-certificate",
        "white-lion-node3=/etc/ambit/node3.pem:" + "d" * 64,
    ]) == 0
    assert observed["node_certificates"] == (
        ("white-lion-node3", cli.Path("/etc/ambit/node3.pem"), "d" * 64),
    )
    assert observed["readiness_timeout_seconds"] == 30
    assert observed["authorization_timeout_seconds"] == 60
    assert observed["timing_destination"] == cli.Path(
        "/var/lib/ambit/timing.json"
    )
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "allocation-launch-authorized"
    assert report["delivered_nodes"] == ["white-lion-node3"]
    assert report["readiness_delivered_nodes"] == ["white-lion-node3"]
    assert report["timing_sha256"] == "c" * 64


def test_verify_timing_cli_requires_exact_digest_and_owner(
    monkeypatch, capsys,
) -> None:
    observed = {}
    monkeypatch.setattr(
        cli, "load_production_distributed_launch_timing",
        lambda path, **kwargs: (
            observed.update(path=path, **kwargs),
            SimpleNamespace(
                disposition="authorized", job_id=14247,
                role="coordinator", run_id="distributed-launch-001",
                step_id="14247.0", terminal_stage="launch-authorized",
            ),
        )[1],
    )
    assert cli.main([
        "verify-timing", "/var/lib/ambit/coordinator-timing.json",
        "--sha256", "a" * 64, "--trusted-uid", "0",
    ]) == 0
    assert observed == {
        "path": cli.Path("/var/lib/ambit/coordinator-timing.json"),
        "expected_sha256": "a" * 64,
        "trusted_uid": 0,
    }
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "authorized"
    assert report["terminal_stage"] == "launch-authorized"


def test_node_cli_reports_only_the_authorized_local_task(
    monkeypatch, capsys,
) -> None:
    observed = {}
    authorization = SimpleNamespace(
        job_id=14247, local_task_id=0, node_name="white-lion-node3",
        step_id="14247.0", task_pid=900,
    )
    monkeypatch.setattr(
        cli, "run_production_distributed_launch_node_daemon",
        lambda **kwargs: (observed.update(kwargs), authorization)[1],
    )
    assert cli.main([
        "node", *SHARED,
        "--local-task-id", "0", "--node-name", "white-lion-node3",
        "--coordinator-address", "10.0.0.1",
        "--coordinator-port", "49491",
        "--coordinator-server-hostname", "ambit-coordinator",
        "--coordinator-certificate", "/etc/ambit/coordinator.pem",
        "--coordinator-certificate-sha256", "f" * 64,
    ]) == 0
    assert observed["coordinator_address"] == "10.0.0.1"
    assert observed["node_name"] == "white-lion-node3"
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "node-launch-authorized"
    assert report["task_pid"] == 900


def test_cli_maps_runtime_refusal_to_data_error(monkeypatch, capsys) -> None:
    def refuse(**_):
        raise RuntimeError("unsafe")

    monkeypatch.setattr(
        cli, "run_production_distributed_launch_node_daemon", refuse
    )
    assert cli.main([
        "node", *SHARED,
        "--local-task-id", "0", "--node-name", "white-lion-node3",
        "--coordinator-address", "10.0.0.1",
        "--coordinator-port", "49491",
        "--coordinator-server-hostname", "ambit-coordinator",
        "--coordinator-certificate", "/etc/ambit/coordinator.pem",
        "--coordinator-certificate-sha256", "f" * 64,
    ]) == 65
    assert "unsafe" in capsys.readouterr().err


def test_configure_node_publishes_canonical_step_configuration(
    monkeypatch, capsys,
) -> None:
    observed = {}
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    monkeypatch.setattr(
        cli, "production_slurm_hook_spool",
        lambda **_: SimpleNamespace(step=cli.Path("/run/ambit/job_14247/step_0")),
    )
    monkeypatch.setattr(
        cli, "write_production_distributed_launch_node_configuration",
        lambda path, value: observed.update(path=path, value=value),
    )
    assert cli.main([
        "configure-node", *SHARED, "--run-id", "distributed-launch-001",
        "--node-name", "white-lion-node3",
        "--coordinator-address", "10.0.0.1",
        "--coordinator-port", "49491",
        "--coordinator-server-hostname", "ambit-coordinator",
        "--coordinator-certificate", "/etc/ambit/coordinator.pem",
        "--coordinator-certificate-sha256", "f" * 64,
    ]) == 0
    assert observed["path"] == cli.Path(
        "/run/ambit/job_14247/step_0/node-transport.json"
    )
    assert observed["value"].certificate_sha256 == "b" * 64
    report = json.loads(capsys.readouterr().out)
    assert report["disposition"] == "node-launch-configuration-published"
    assert len(report["configuration_sha256"]) == 64
