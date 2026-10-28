"""Root-controlled runnable boundary for distributed Slurm launch admission."""

from __future__ import annotations

import hashlib
import os
import secrets
import stat
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .production_distributed_launch_coordinator import (
    ProductionDistributedLaunchCoordinator,
    ProductionDistributedLaunchCoordinatorAuthorization,
)
from .production_distributed_launch_service import (
    ProductionDistributedReadinessCoordinatorExchange,
    ProductionDistributedReadinessCoordinatorServiceResult,
    run_production_distributed_launch_coordinator_exchange,
    run_production_distributed_launch_node_exchange,
    run_production_distributed_readiness_node_exchange,
)
from .production_distributed_readiness_coordinator import (
    ProductionDistributedReadinessCoordinator,
)
from .production_distributed_launch_socket_linux import (
    accept_production_distributed_launch_connections,
    connect_production_distributed_launch_coordinator,
    open_production_distributed_launch_listener,
    production_certificate_der_sha256,
)
from .production_distributed_launch_transport_tls import (
    production_launch_client_ssl_context,
    production_launch_server_ssl_context,
)
from .production_distributed_slurm_hook_helper import (
    await_production_slurm_post_fork_records,
    load_production_slurm_allocation_authorization,
    load_production_slurm_hook_plan,
    publish_production_slurm_allocation_authorization,
    production_slurm_hook_spool,
)
from .schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportSession,
    ProductionDistributedReadinessTransportSession,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
)
from .schemas.production_distributed_launch_timing import (
    ProductionDistributedLaunchTiming,
    ProductionDistributedLaunchTimingMilestone,
)
from .storage.json_production_distributed_launch_timing import (
    write_production_distributed_launch_timing,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
)


_MAX_TRUSTED_FILE_BYTES = 16 * 1024 * 1024


class ProductionDistributedLaunchDaemonLinuxError(RuntimeError):
    """Raised when the privileged distributed launch process cannot run safely."""


@dataclass(frozen=True)
class ProductionDistributedTwoPhaseCoordinatorResult:
    """Readiness and launch decisions from one coordinator lifecycle."""

    readiness: ProductionDistributedReadinessCoordinatorServiceResult
    authorization: ProductionDistributedLaunchCoordinatorAuthorization
    delivered_nodes: tuple[str, ...]
    timing_sha256: str


def _digest(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            f"{field} must be SHA-256"
        )
    return value


def _trusted_file_sha256(
    path: Path, *, trusted_uid: int, expected_sha256: str | None = None
) -> str:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            "trusted file path is invalid"
        )
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            or before.st_size < 1
            or before.st_size > _MAX_TRUSTED_FILE_BYTES
        ):
            raise OSError("unsafe")
        digest = hashlib.sha256()
        total = 0
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            total += len(block)
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedLaunchDaemonLinuxError(
            f"trusted file is unavailable or unsafe: {path}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_size,
        item.st_mtime_ns, item.st_ctime_ns,
    )
    if identity(before) != identity(after) or total != before.st_size:
        raise ProductionDistributedLaunchDaemonLinuxError(
            f"trusted file changed while read: {path}"
        )
    actual = digest.hexdigest()
    if expected_sha256 is not None and actual != _digest(
        expected_sha256, "expected file digest"
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            f"trusted file digest disagrees: {path}"
        )
    return actual


def _root_boundary(effective_uid: int | None, trusted_uid: int) -> None:
    uid = os.geteuid() if effective_uid is None else effective_uid
    if (
        uid != 0
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            "distributed launch daemon must cross the trusted root boundary"
        )


def _deadline(timeout_seconds: float) -> float:
    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not 0 < timeout_seconds <= 300
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            "distributed launch deadline is invalid"
        )
    return time.monotonic() + float(timeout_seconds)


def _integral_timeout_seconds(value: object, field: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not float(value).is_integer()
        or not 1 <= int(value) <= 300
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            f"{field} must be an integral number of seconds from 1 to 300"
        )
    return int(value)


def _close(value: object) -> None:
    close = getattr(value, "close", None)
    if callable(close):
        close()


def run_production_distributed_launch_coordinator_daemon(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    bind_address: str,
    port: int,
    certificate: Path,
    certificate_sha256: str,
    private_key: Path,
    private_key_sha256: str,
    certificate_authority: Path,
    certificate_authority_sha256: str,
    node_certificates: tuple[tuple[str, Path, str], ...],
    transport_implementation: Path,
    transport_implementation_sha256: str,
    readiness_timeout_seconds: float,
    authorization_timeout_seconds: float,
    timing_destination: Path,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> ProductionDistributedTwoPhaseCoordinatorResult:
    """Authorize readiness first, then task launch, on one trusted listener."""

    _root_boundary(effective_uid, trusted_uid)
    readiness_timeout = _integral_timeout_seconds(
        readiness_timeout_seconds, "readiness timeout"
    )
    authorization_timeout = _integral_timeout_seconds(
        authorization_timeout_seconds, "authorization timeout"
    )
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, plan_sha256 = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    implementation_sha256 = _trusted_file_sha256(
        transport_implementation,
        trusted_uid=trusted_uid,
        expected_sha256=transport_implementation_sha256,
    )
    for path, digest in (
        (certificate, certificate_sha256),
        (private_key, private_key_sha256),
        (certificate_authority, certificate_authority_sha256),
    ):
        _trusted_file_sha256(
            path, trusted_uid=trusted_uid, expected_sha256=digest
        )
    if (
        not isinstance(node_certificates, tuple)
        or tuple(node for node, _, _ in node_certificates)
        != plan.expected_nodes
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node certificate paths must exactly cover the frozen allocation"
        )
    expected_certificates = []
    for node_name, node_certificate, node_certificate_sha256 in node_certificates:
        _trusted_file_sha256(
            node_certificate,
            trusted_uid=trusted_uid,
            expected_sha256=node_certificate_sha256,
        )
        expected_certificates.append(
            (node_name, production_certificate_der_sha256(node_certificate))
        )
    started_at_utc = datetime.now(timezone.utc)
    started_monotonic_ns = time.monotonic_ns()
    milestones: list[ProductionDistributedLaunchTimingMilestone] = []
    readiness_delivered: tuple[str, ...] = ()
    authorization_delivered: tuple[str, ...] = ()
    stage = "listener"
    listener: object | None = None
    readiness_connections: tuple[object, ...] = ()
    launch_connections: tuple[object, ...] = ()
    try:
        context = production_launch_server_ssl_context(
            certificate=certificate,
            private_key=private_key,
            certificate_authority=certificate_authority,
        )
        listener = open_production_distributed_launch_listener(
            bind_address=bind_address,
            port=port,
            backlog=len(plan.expected_nodes),
        )
        milestones.append(ProductionDistributedLaunchTimingMilestone(
            name="listener-ready",
            elapsed_monotonic_ns=time.monotonic_ns() - started_monotonic_ns,
        ))
        stage = "readiness"
        deadline = _deadline(readiness_timeout)
        readiness_coordinator = ProductionDistributedReadinessCoordinator(
            plan=plan,
            plan_sha256=plan_sha256,
            step_id=f"{job_id}.{step_number}",
            expected_peer_certificate_sha256=tuple(expected_certificates),
            expected_transport_implementation_sha256=implementation_sha256,
            deadline_monotonic=deadline,
        )
        response_deadline = deadline + min(
            float(readiness_timeout), 30.0
        )
        readiness_exchange = ProductionDistributedReadinessCoordinatorExchange(
            coordinator=readiness_coordinator,
            response_deadline_monotonic=response_deadline,
        )
        while (
            len(readiness_coordinator.readiness)
            + len(readiness_coordinator.failures)
            < len(plan.expected_nodes)
            and time.monotonic() < deadline
        ):
            accepted = accept_production_distributed_launch_connections(
                listener=listener,
                tls_context=context,
                expected_connections=1,
                deadline_monotonic=deadline,
            )
            if not accepted:
                continue
            connection = accepted[0]
            readiness_connections += (connection,)
            try:
                readiness_exchange.accept_connection(connection)
            except Exception:
                continue
        readiness = readiness_exchange.complete(
            assessed_at_utc=datetime.now(timezone.utc)
        )
        readiness_delivered = tuple(sorted(readiness.delivered_nodes))
        allocation = readiness.coordination.authorization
        if allocation is None:
            raise ProductionDistributedLaunchDaemonLinuxError(
                "allocation readiness was not authorized"
            )
        # The coordinator can share a compute node with one node daemon.  Only
        # node daemons publish the allocation decision into their local
        # write-once spool; coordinator publication would consume node1's
        # destination before node1 receives the authenticated response.
        allocation_sha256 = hashlib.sha256(
            encode_production_distributed_capture_record(allocation)
        ).hexdigest()
        milestones.append(ProductionDistributedLaunchTimingMilestone(
            name="readiness-authorized",
            elapsed_monotonic_ns=time.monotonic_ns() - started_monotonic_ns,
        ))
        for connection in readiness_connections:
            _close(connection)
        readiness_connections = ()

        stage = "authorization"
        launch_deadline = _deadline(authorization_timeout)
        launch_connections = accept_production_distributed_launch_connections(
            listener=listener,
            tls_context=context,
            expected_connections=len(plan.expected_nodes),
            deadline_monotonic=launch_deadline,
        )
        if not launch_connections:
            raise ProductionDistributedLaunchDaemonLinuxError(
                "no authenticated launch node connected before the deadline"
            )
        launch_coordinator = ProductionDistributedLaunchCoordinator(
            plan=plan,
            plan_sha256=plan_sha256,
            allocation_authorization=allocation,
            allocation_authorization_sha256=allocation_sha256,
            step_id=f"{job_id}.{step_number}",
            expected_peer_certificate_sha256=tuple(expected_certificates),
            expected_transport_implementation_sha256=implementation_sha256,
            deadline_monotonic=launch_deadline,
        )
        launch = run_production_distributed_launch_coordinator_exchange(
            coordinator=launch_coordinator,
            connections=launch_connections,
            authorized_at_utc=datetime.now(timezone.utc),
        )
        authorization_delivered = tuple(sorted(launch.delivered_nodes))
        milestones.append(ProductionDistributedLaunchTimingMilestone(
            name="launch-authorized",
            elapsed_monotonic_ns=time.monotonic_ns() - started_monotonic_ns,
        ))
        timing_sha256 = write_production_distributed_launch_timing(
            timing_destination,
            ProductionDistributedLaunchTiming(
                run_id=plan.run_id,
                job_id=plan.job_id,
                step_id=f"{job_id}.{step_number}",
                role="coordinator",
                node_name=os.uname().nodename,
                expected_nodes=plan.expected_nodes,
                readiness_delivered_nodes=readiness_delivered,
                authorization_delivered_nodes=authorization_delivered,
                readiness_timeout_seconds=readiness_timeout,
                authorization_timeout_seconds=authorization_timeout,
                milestones=tuple(milestones),
                disposition="authorized",
                terminal_stage="launch-authorized",
                reason_code=None,
                started_at_utc=started_at_utc,
                completed_at_utc=datetime.now(timezone.utc),
            ),
        )
        return ProductionDistributedTwoPhaseCoordinatorResult(
            readiness=readiness,
            authorization=launch.authorization,
            delivered_nodes=launch.delivered_nodes,
            timing_sha256=timing_sha256,
        )
    except Exception:
        write_production_distributed_launch_timing(
            timing_destination,
            ProductionDistributedLaunchTiming(
                run_id=plan.run_id,
                job_id=plan.job_id,
                step_id=f"{job_id}.{step_number}",
                role="coordinator",
                node_name=os.uname().nodename,
                expected_nodes=plan.expected_nodes,
                readiness_delivered_nodes=readiness_delivered,
                authorization_delivered_nodes=authorization_delivered,
                readiness_timeout_seconds=readiness_timeout,
                authorization_timeout_seconds=authorization_timeout,
                milestones=tuple(milestones),
                disposition="failed",
                terminal_stage=stage,
                reason_code=f"{stage}-failed",
                started_at_utc=started_at_utc,
                completed_at_utc=datetime.now(timezone.utc),
            ),
        )
        raise
    finally:
        for connection in readiness_connections:
            _close(connection)
        for connection in launch_connections:
            _close(connection)
        if listener is not None:
            _close(listener)


def run_production_distributed_launch_node_daemon(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    local_task_id: int,
    node_name: str,
    coordinator_address: str,
    coordinator_port: int,
    coordinator_server_hostname: str,
    certificate: Path,
    certificate_sha256: str,
    private_key: Path,
    private_key_sha256: str,
    certificate_authority: Path,
    certificate_authority_sha256: str,
    coordinator_certificate: Path,
    coordinator_certificate_sha256: str,
    transport_implementation: Path,
    transport_implementation_sha256: str,
    timeout_seconds: float,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> ProductionSlurmNodeTaskAuthorization:
    """Submit one node's local hook evidence and publish its decision."""

    _root_boundary(effective_uid, trusted_uid)
    deadline = _deadline(timeout_seconds)
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, plan_sha256 = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    _, allocation_sha256 = load_production_slurm_allocation_authorization(
        spool=spool, trusted_uid=trusted_uid
    )
    if node_name not in plan.expected_nodes:
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node daemon is outside the frozen allocation"
        )
    implementation_sha256 = _trusted_file_sha256(
        transport_implementation,
        trusted_uid=trusted_uid,
        expected_sha256=transport_implementation_sha256,
    )
    for path, digest in (
        (certificate, certificate_sha256),
        (private_key, private_key_sha256),
        (certificate_authority, certificate_authority_sha256),
        (coordinator_certificate, coordinator_certificate_sha256),
    ):
        _trusted_file_sha256(
            path, trusted_uid=trusted_uid, expected_sha256=digest
        )
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node coordination deadline expired before local evidence"
        )
    registration, fork = await_production_slurm_post_fork_records(
        spool=spool,
        node_name=node_name,
        local_task_id=local_task_id,
        timeout_seconds=remaining,
        trusted_uid=trusted_uid,
    )
    session = ProductionDistributedLaunchTransportSession(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id=f"{job_id}.{step_number}",
        node_name=node_name,
        boot_id=fork.boot_id,
        session_nonce=secrets.token_hex(32),
        plan_sha256=plan_sha256,
        allocation_authorization_sha256=allocation_sha256,
        peer_certificate_sha256=production_certificate_der_sha256(certificate),
        transport_implementation_sha256=implementation_sha256,
        established_at_utc=datetime.now(timezone.utc),
    )
    context = production_launch_client_ssl_context(
        certificate=certificate,
        private_key=private_key,
        certificate_authority=certificate_authority,
    )
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node coordination deadline expired"
        )
    connection = connect_production_distributed_launch_coordinator(
        address=coordinator_address,
        port=coordinator_port,
        server_hostname=coordinator_server_hostname,
        tls_context=context,
        timeout_seconds=remaining,
    )
    try:
        return run_production_distributed_launch_node_exchange(
            connection=connection,
            session=session,
            expected_coordinator_certificate_sha256=(
                production_certificate_der_sha256(coordinator_certificate)
            ),
            registration=registration,
            task_fork=fork,
            authorization_destination=(
                spool.authorizations / f"{node_name}.{local_task_id}.json"
            ),
            sent_at_utc=datetime.now(timezone.utc),
            deadline_monotonic=deadline,
        )
    finally:
        _close(connection)


def run_production_distributed_readiness_node_daemon(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    node_name: str,
    outcome: ProductionNodeCaptureReady | ProductionNodeCaptureFailure,
    coordinator_address: str,
    coordinator_port: int,
    coordinator_server_hostname: str,
    certificate: Path,
    certificate_sha256: str,
    private_key: Path,
    private_key_sha256: str,
    certificate_authority: Path,
    certificate_authority_sha256: str,
    coordinator_certificate: Path,
    coordinator_certificate_sha256: str,
    transport_implementation: Path,
    transport_implementation_sha256: str,
    timeout_seconds: float,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> ProductionDistributedLaunchAuthorization:
    """Report local capture activation and publish only global authorization."""

    _root_boundary(effective_uid, trusted_uid)
    deadline = _deadline(timeout_seconds)
    response_deadline = deadline + min(float(timeout_seconds), 30.0)
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, plan_sha256 = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    if (
        not isinstance(
            outcome, (ProductionNodeCaptureReady, ProductionNodeCaptureFailure)
        )
        or node_name not in plan.expected_nodes
        or outcome.run_id != plan.run_id
        or outcome.job_id != plan.job_id
        or outcome.node_name != node_name
        or outcome.nonce != plan.nonce
        or outcome.cluster_name != plan.cluster_name
    ):
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node readiness outcome disagrees with the frozen allocation"
        )
    implementation_sha256 = _trusted_file_sha256(
        transport_implementation,
        trusted_uid=trusted_uid,
        expected_sha256=transport_implementation_sha256,
    )
    for path, digest in (
        (certificate, certificate_sha256),
        (private_key, private_key_sha256),
        (certificate_authority, certificate_authority_sha256),
        (coordinator_certificate, coordinator_certificate_sha256),
    ):
        _trusted_file_sha256(
            path, trusted_uid=trusted_uid, expected_sha256=digest
        )
    session = ProductionDistributedReadinessTransportSession(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id=f"{job_id}.{step_number}",
        node_name=node_name,
        boot_id=outcome.boot_id,
        session_nonce=secrets.token_hex(32),
        plan_sha256=plan_sha256,
        peer_certificate_sha256=production_certificate_der_sha256(certificate),
        transport_implementation_sha256=implementation_sha256,
        established_at_utc=datetime.now(timezone.utc),
    )
    context = production_launch_client_ssl_context(
        certificate=certificate,
        private_key=private_key,
        certificate_authority=certificate_authority,
    )
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ProductionDistributedLaunchDaemonLinuxError(
            "node readiness deadline expired"
        )
    connection = connect_production_distributed_launch_coordinator(
        address=coordinator_address,
        port=coordinator_port,
        server_hostname=coordinator_server_hostname,
        tls_context=context,
        timeout_seconds=remaining,
    )
    try:
        authorization = run_production_distributed_readiness_node_exchange(
            connection=connection,
            session=session,
            expected_coordinator_certificate_sha256=(
                production_certificate_der_sha256(coordinator_certificate)
            ),
            outcome=outcome,
            sent_at_utc=datetime.now(timezone.utc),
            deadline_monotonic=response_deadline,
        )
        publish_production_slurm_allocation_authorization(
            spool=spool,
            authorization=authorization,
            trusted_uid=trusted_uid,
        )
        return authorization
    finally:
        _close(connection)
