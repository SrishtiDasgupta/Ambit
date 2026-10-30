from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_distributed_launch_daemon_linux as daemon
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
)
from src.ambit.schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from src.ambit.schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)
from src.ambit.storage.json_production_distributed_launch_timing import (
    load_production_distributed_launch_timing,
)


NOW = datetime(2026, 10, 28, 0, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "11111111-1111-4111-8111-111111111111"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Closable:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="daemon-001", nonce="a" * 64, cluster_name="white-lion",
        job_id=14247, expected_nodes=(NODE,), release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _spool(
    tmp_path: Path, *, include_authorization: bool = True
) -> tuple[Path, int, tuple[Path, ...]]:
    uid = os.getuid()
    root = tmp_path / "spool"
    step = root / "job_14247/step_0"
    directories = (
        root, step.parent, step,
        step / "registrations", step / "forks", step / "subjects",
        step / "authorizations", step / "launch-gate-timings",
    )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
    for directory in directories:
        directory.chmod(0o700)
    plan = _plan()
    write_production_distributed_capture_plan(step / "plan.json", plan)
    authorization = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id,
        plan_sha256=production_distributed_capture_sha256(plan),
        registration_set_sha256="e" * 64,
        expected_nodes=plan.expected_nodes, authorized_at_utc=NOW,
    )
    if include_authorization:
        write_production_distributed_capture_record(
            step / "allocation-authorization.json", authorization
        )
    files = tuple(tmp_path / name for name in (
        "server.pem", "server.key", "ca.pem", "node.pem", "daemon.pyz"
    ))
    for path in files:
        path.write_bytes(path.name.encode("ascii"))
    return root, uid, files


def _records() -> tuple[
    ProductionNetworkStepRegistration, ProductionSlurmTaskForkObservation
]:
    registration = ProductionNetworkStepRegistration(
        run_id="daemon-001", job_id=14247, step_id="14247.0",
        node_name=NODE, boot_id=BOOT,
        step_cgroup_path="/slurm/job_14247/step_0", step_cgroup_id=9,
        local_task_count=1, subject_identity_sha256="f" * 64,
        registered_at_utc=NOW,
    )
    fork = ProductionSlurmTaskForkObservation(
        run_id="daemon-001", job_id=14247, step_id="14247.0",
        node_name=NODE, local_task_id=0, task_pid=900, boot_id=BOOT,
        process_start_ticks=10,
        step_cgroup_path="/slurm/job_14247/step_0", step_cgroup_id=9,
        process_lifetime_identity_sha256="f" * 64, observed_at_utc=NOW,
    )
    return registration, fork


def test_coordinator_uses_exact_plan_membership_and_closes_sockets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, uid, files = _spool(tmp_path, include_authorization=False)
    certificate, key, ca, node_certificate, implementation = files
    listener = Closable()
    readiness_connection = Closable()
    launch_connection = Closable()
    launch_authorization = object()
    observed: dict[str, object] = {}
    monkeypatch.setattr(
        daemon, "production_certificate_der_sha256", lambda _: "1" * 64
    )
    monkeypatch.setattr(
        daemon.os, "uname", lambda: SimpleNamespace(nodename=NODE)
    )
    monkeypatch.setattr(
        daemon, "production_launch_server_ssl_context", lambda **_: object()
    )
    monkeypatch.setattr(
        daemon, "open_production_distributed_launch_listener",
        lambda **kwargs: (observed.update(listener=kwargs), listener)[1],
    )

    def accept_connections(**kwargs):
        if "readiness_accept" not in observed:
            observed["readiness_accept"] = kwargs
            return (readiness_connection,)
        observed["launch_accept"] = kwargs
        return (launch_connection,)

    monkeypatch.setattr(
        daemon, "accept_production_distributed_launch_connections",
        accept_connections,
    )
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=_plan().run_id, job_id=_plan().job_id,
        plan_sha256=production_distributed_capture_sha256(_plan()),
        registration_set_sha256="e" * 64,
        expected_nodes=_plan().expected_nodes, authorized_at_utc=NOW,
    )
    class ReadinessExchange:
        def __init__(self, **kwargs):
            observed["readiness"] = kwargs
            self.coordinator = kwargs["coordinator"]

        def accept_connection(self, connection):
            observed["readiness_connection"] = connection
            self.coordinator.readiness[NODE] = object()

        def complete(self, **kwargs):
            observed["readiness_complete"] = kwargs
            return SimpleNamespace(
                coordination=SimpleNamespace(authorization=allocation),
                delivered_nodes=(NODE,),
            )

    monkeypatch.setattr(
        daemon,
        "ProductionDistributedReadinessCoordinatorExchange",
        ReadinessExchange,
    )
    monkeypatch.setattr(
        daemon, "run_production_distributed_launch_coordinator_exchange",
        lambda **kwargs: (
            observed.update(launch=kwargs),
            SimpleNamespace(
                authorization=launch_authorization,
                delivered_nodes=(NODE,),
            ),
        )[1],
    )

    result = daemon.run_production_distributed_launch_coordinator_daemon(
        coordination_root=root, job_id=14247, step_number=0,
        bind_address="10.0.0.3", port=49491, certificate=certificate,
        certificate_sha256=_sha256(certificate),
        private_key=key, private_key_sha256=_sha256(key),
        certificate_authority=ca,
        certificate_authority_sha256=_sha256(ca),
        node_certificates=(
            (NODE, node_certificate, _sha256(node_certificate)),
        ),
        transport_implementation=implementation,
        transport_implementation_sha256=daemon._trusted_file_sha256(
            implementation, trusted_uid=uid
        ),
        readiness_timeout_seconds=1,
        authorization_timeout_seconds=1,
        timing_destination=tmp_path / "coordinator-timing.json",
        effective_uid=0, trusted_uid=uid,
    )
    assert result.authorization is launch_authorization
    assert result.delivered_nodes == (NODE,)
    assert observed["listener"] == {
        "bind_address": "10.0.0.3", "port": 49491, "backlog": 1
    }
    assert observed["readiness"]["coordinator"].expected_certificates == {
        NODE: "1" * 64
    }
    assert observed["launch"]["coordinator"].expected_certificates == {
        NODE: "1" * 64
    }
    assert observed["launch"]["coordinator"].allocation_authorization == (
        allocation
    )
    assert not (
        root / "job_14247/step_0/allocation-authorization.json"
    ).exists()
    assert observed["launch"][
        "coordinator"
    ].allocation_authorization_sha256 == hashlib.sha256(
        encode_production_distributed_capture_record(allocation)
    ).hexdigest()
    assert listener.closed
    assert readiness_connection.closed and launch_connection.closed
    assert result.timing_sha256 == _sha256(
        tmp_path / "coordinator-timing.json"
    )


def test_coordinator_retains_failure_timing_before_any_node_connects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, uid, files = _spool(tmp_path, include_authorization=False)
    certificate, key, ca, node_certificate, implementation = files
    destination = tmp_path / "failed-coordinator-timing.json"
    monkeypatch.setattr(
        daemon, "production_certificate_der_sha256", lambda _: "1" * 64
    )
    monkeypatch.setattr(
        daemon.os, "uname", lambda: SimpleNamespace(nodename=NODE)
    )
    monkeypatch.setattr(
        daemon, "production_launch_server_ssl_context", lambda **_: object()
    )
    monkeypatch.setattr(
        daemon, "open_production_distributed_launch_listener",
        lambda **_: (_ for _ in ()).throw(RuntimeError("bind failed")),
    )
    with pytest.raises(RuntimeError, match="bind failed"):
        daemon.run_production_distributed_launch_coordinator_daemon(
            coordination_root=root, job_id=14247, step_number=0,
            bind_address="10.0.0.3", port=49491,
            certificate=certificate, certificate_sha256=_sha256(certificate),
            private_key=key, private_key_sha256=_sha256(key),
            certificate_authority=ca,
            certificate_authority_sha256=_sha256(ca),
            node_certificates=(
                (NODE, node_certificate, _sha256(node_certificate)),
            ),
            transport_implementation=implementation,
            transport_implementation_sha256=_sha256(implementation),
            readiness_timeout_seconds=1,
            authorization_timeout_seconds=1,
            timing_destination=destination,
            effective_uid=0, trusted_uid=uid,
        )
    timing = load_production_distributed_launch_timing(
        destination, expected_sha256=_sha256(destination), trusted_uid=uid
    )
    assert timing.disposition == "failed"
    assert timing.terminal_stage == "listener"
    assert timing.reason_code == "listener-failed"


def test_node_binds_session_to_local_evidence_and_exact_certificates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, uid, files = _spool(tmp_path)
    certificate, key, ca, coordinator_certificate, implementation = files
    registration, fork = _records()
    connection = Closable()
    marker = object()
    observed: dict[str, object] = {}
    monkeypatch.setattr(
        daemon, "production_certificate_der_sha256",
        lambda path: "2" * 64 if path == certificate else "3" * 64,
    )
    monkeypatch.setattr(
        daemon, "await_production_slurm_post_fork_records",
        lambda **_: (registration, fork),
    )
    monkeypatch.setattr(
        daemon, "production_launch_client_ssl_context", lambda **_: object()
    )
    monkeypatch.setattr(
        daemon, "connect_production_distributed_launch_coordinator",
        lambda **kwargs: (observed.update(connect=kwargs), connection)[1],
    )
    monkeypatch.setattr(
        daemon, "run_production_distributed_launch_node_exchange",
        lambda **kwargs: (observed.update(exchange=kwargs), marker)[1],
    )

    result = daemon.run_production_distributed_launch_node_daemon(
        coordination_root=root, job_id=14247, step_number=0,
        local_task_id=0, node_name=NODE,
        coordinator_address="10.0.0.1", coordinator_port=49491,
        coordinator_server_hostname="ambit-coordinator",
        certificate=certificate, certificate_sha256=_sha256(certificate),
        private_key=key, private_key_sha256=_sha256(key),
        certificate_authority=ca,
        certificate_authority_sha256=_sha256(ca),
        coordinator_certificate=coordinator_certificate,
        coordinator_certificate_sha256=_sha256(coordinator_certificate),
        transport_implementation=implementation,
        transport_implementation_sha256=daemon._trusted_file_sha256(
            implementation, trusted_uid=uid
        ),
        timeout_seconds=1, effective_uid=0, trusted_uid=uid,
    )
    assert result is marker
    session = observed["exchange"]["session"]
    assert session.node_name == NODE
    assert session.boot_id == BOOT
    assert session.peer_certificate_sha256 == "2" * 64
    assert observed["exchange"]["expected_coordinator_certificate_sha256"] == (
        "3" * 64
    )
    assert connection.closed


def test_readiness_node_publishes_only_returned_global_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, uid, files = _spool(tmp_path, include_authorization=False)
    certificate, key, ca, coordinator_certificate, implementation = files
    plan = _plan()
    plan_sha256 = production_distributed_capture_sha256(plan)
    ready = daemon.ProductionNodeCaptureReady(
        run_id=plan.run_id, nonce=plan.nonce,
        cluster_name=plan.cluster_name, job_id=plan.job_id,
        node_name=NODE, boot_id=BOOT,
        job_cgroup_path="/slurm/job_14247", job_cgroup_id=14247,
        activation_implementation_sha256="4" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 1) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )
    authorization = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id,
        plan_sha256=plan_sha256, registration_set_sha256="e" * 64,
        expected_nodes=plan.expected_nodes, authorized_at_utc=NOW,
    )
    connection = Closable()
    observed: dict[str, object] = {}
    monkeypatch.setattr(
        daemon, "production_certificate_der_sha256",
        lambda path: "2" * 64 if path == certificate else "3" * 64,
    )
    monkeypatch.setattr(
        daemon, "production_launch_client_ssl_context", lambda **_: object()
    )
    monkeypatch.setattr(
        daemon, "connect_production_distributed_launch_coordinator",
        lambda **kwargs: (observed.update(connect=kwargs), connection)[1],
    )
    monkeypatch.setattr(
        daemon, "run_production_distributed_readiness_node_exchange",
        lambda **kwargs: (
            observed.update(exchange=kwargs), authorization
        )[1],
    )

    result = daemon.run_production_distributed_readiness_node_daemon(
        coordination_root=root, job_id=14247, step_number=0,
        node_name=NODE, outcome=ready,
        coordinator_address="10.0.0.1", coordinator_port=49491,
        coordinator_server_hostname="ambit-coordinator",
        certificate=certificate, certificate_sha256=_sha256(certificate),
        private_key=key, private_key_sha256=_sha256(key),
        certificate_authority=ca,
        certificate_authority_sha256=_sha256(ca),
        coordinator_certificate=coordinator_certificate,
        coordinator_certificate_sha256=_sha256(coordinator_certificate),
        transport_implementation=implementation,
        transport_implementation_sha256=_sha256(implementation),
        timeout_seconds=1, effective_uid=0, trusted_uid=uid,
    )

    assert result == authorization
    assert observed["exchange"]["outcome"] == ready
    assert observed["exchange"]["session"].boot_id == BOOT
    assert daemon.load_production_slurm_allocation_authorization(
        spool=daemon.production_slurm_hook_spool(
            coordination_root=root, job_id=14247, step_number=0,
            trusted_uid=uid,
        ),
        trusted_uid=uid,
    )[0] == authorization
    assert connection.closed


def test_daemons_require_the_privileged_boundary(tmp_path: Path) -> None:
    root, uid, files = _spool(tmp_path)
    certificate, key, ca, node_certificate, implementation = files
    with pytest.raises(
        daemon.ProductionDistributedLaunchDaemonLinuxError,
        match="trusted root boundary",
    ):
        daemon.run_production_distributed_launch_coordinator_daemon(
            coordination_root=root, job_id=14247, step_number=0,
            bind_address="10.0.0.3", port=49491, certificate=certificate,
            certificate_sha256=_sha256(certificate),
            private_key=key, private_key_sha256=_sha256(key),
            certificate_authority=ca,
            certificate_authority_sha256=_sha256(ca),
            node_certificates=(
                (NODE, node_certificate, _sha256(node_certificate)),
            ),
            transport_implementation=implementation,
            transport_implementation_sha256="0" * 64,
            readiness_timeout_seconds=1,
            authorization_timeout_seconds=1,
            timing_destination=tmp_path / "coordinator-timing.json",
            effective_uid=uid + 1, trusted_uid=uid,
        )


def test_node_refuses_changed_preregistered_tls_material(
    tmp_path: Path,
) -> None:
    root, uid, files = _spool(tmp_path)
    certificate, key, ca, coordinator_certificate, implementation = files
    certificate_digest = _sha256(certificate)
    certificate.write_bytes(b"substituted-certificate")
    with pytest.raises(
        daemon.ProductionDistributedLaunchDaemonLinuxError,
        match="trusted file digest disagrees",
    ):
        daemon.run_production_distributed_launch_node_daemon(
            coordination_root=root, job_id=14247, step_number=0,
            local_task_id=0, node_name=NODE,
            coordinator_address="10.0.0.1", coordinator_port=49491,
            coordinator_server_hostname="ambit-coordinator",
            certificate=certificate, certificate_sha256=certificate_digest,
            private_key=key, private_key_sha256=_sha256(key),
            certificate_authority=ca,
            certificate_authority_sha256=_sha256(ca),
            coordinator_certificate=coordinator_certificate,
            coordinator_certificate_sha256=_sha256(coordinator_certificate),
            transport_implementation=implementation,
            transport_implementation_sha256=_sha256(implementation),
            timeout_seconds=1, effective_uid=0, trusted_uid=uid,
        )
