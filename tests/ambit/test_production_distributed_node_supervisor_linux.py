from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_capture_linux import (
    ProductionDistributedNodeIdentity,
)
from src.ambit.production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
    ProductionDistributedNodeLiveCapture,
)
from src.ambit.production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
    ProductionDistributedNodeSupervisorLinuxError,
    _activation_request,
    _canonical_request,
    _registration_request,
    _decode_status,
    request_production_distributed_node_supervisor,
    run_production_distributed_deferred_node_supervisor,
    run_production_distributed_node_supervisor,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    decode_production_distributed_capture_record,
)


NOW = datetime(2026, 10, 27, 23, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
RUN = "distributed-supervisor-001"
JOB = 14260


class _Runtime:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.abort_reasons: list[str] = []
        self.finalize_count = 0
        self.registrations = []

    @property
    def channel_preconditions(self):
        return ()

    def abort(self, reason: str) -> None:
        self.abort_reasons.append(reason)

    def finalize(self) -> ProductionDistributedNodeFinalization:
        self.finalize_count += 1
        manifest = self.root / "manifest"
        outcome = self.root / "outcome"
        manifest.write_bytes(b"manifest\n")
        outcome.write_bytes(b"outcome\n")
        return ProductionDistributedNodeFinalization(
            manifest, outcome, True, ()
        )

    def register_rank(self, request) -> None:
        self.registrations.append(request)


def _live(root: Path) -> tuple[ProductionDistributedNodeLiveCapture, _Runtime]:
    runtime = _Runtime(root)
    identity = ProductionDistributedNodeIdentity(
        node_name=NODE,
        boot_id="11111111-1111-4111-8111-111111111111",
        job_cgroup_path=Path(f"/sys/fs/cgroup/slurm/job_{JOB}"),
        job_cgroup_id=99,
        activation_implementation_sha256="a" * 64,
    )
    ready = ProductionNodeCaptureReady(
        run_id=RUN,
        nonce="b" * 64,
        cluster_name="white-lion",
        job_id=JOB,
        node_name=NODE,
        boot_id=identity.boot_id,
        job_cgroup_path=str(identity.job_cgroup_path),
        job_cgroup_id=identity.job_cgroup_id,
        activation_implementation_sha256=(
            identity.activation_implementation_sha256
        ),
        channel_precondition_sha256=tuple(
            (channel, f"{index + 1:064x}")
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )
    return ProductionDistributedNodeLiveCapture(identity, ready, runtime), runtime


class _Connection:
    def __init__(self, request: bytes) -> None:
        self.request = request
        self.response = bytearray()
        self.timeout = None

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def settimeout(self, value: float) -> None:
        self.timeout = value

    def recv(self, _: int) -> bytes:
        request, self.request = self.request, b""
        return request

    def sendall(self, payload: bytes) -> None:
        self.response.extend(payload)


class _Listener:
    def __init__(self, connections: list[_Connection]) -> None:
        self.connections = connections
        self.closed = False

    def accept(self):
        return self.connections.pop(0), None

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def control_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="ambit-supervisor-", dir="/private/tmp"))
    root.chmod(0o700)
    try:
        yield root
    finally:
        shutil.rmtree(root)


def test_supervisor_bridges_status_and_finalization_processes(
    tmp_path: Path, control_root: Path,
) -> None:
    socket_path = control_root / "supervisor.sock"
    live, runtime = _live(tmp_path)
    status = _Connection(_canonical_request("status"))
    finalize = _Connection(_canonical_request("finalize"))
    listener = _Listener([status, finalize])
    cleaned = []
    terminal = run_production_distributed_node_supervisor(
        live=live,
        socket_path=socket_path,
        terminal_path=tmp_path / "terminal.json",
        failure_evidence_path=tmp_path / "failure.json",
        effective_uid=0,
        trusted_uid=os.getuid(),
        peer_uid_observer=lambda _: os.getuid(),
        listener_factory=lambda *_: (listener, (1, 2)),
        socket_cleaner=lambda *value: cleaned.append(value),
    )
    ready_response = decode_production_distributed_capture_record(
        bytes(status.response)
    )
    terminal_response = decode_production_distributed_capture_record(
        bytes(finalize.response)
    )

    assert ready_response == live.ready
    assert terminal_response == terminal
    assert terminal.qualified is True
    assert runtime.finalize_count == 1
    assert runtime.abort_reasons == []
    assert listener.closed
    assert cleaned == [(socket_path, (1, 2))]


def test_supervisor_aborts_owned_runtime_for_untrusted_control(
    tmp_path: Path, control_root: Path,
) -> None:
    socket_path = control_root / "supervisor.sock"
    live, runtime = _live(tmp_path)
    connection = _Connection(_canonical_request("status"))
    listener = _Listener([connection])
    with pytest.raises(
        ProductionDistributedNodeSupervisorLinuxError,
        match="peer is not trusted",
    ):
        run_production_distributed_node_supervisor(
            live=live,
            socket_path=socket_path,
            terminal_path=tmp_path / "terminal.json",
            failure_evidence_path=tmp_path / "failure.json",
            effective_uid=0,
            trusted_uid=os.getuid(),
            peer_uid_observer=lambda _: os.getuid() + 1,
            listener_factory=lambda *_: (listener, (1, 2)),
            socket_cleaner=lambda *_: None,
        )

    assert runtime.abort_reasons == ["distributed-node-supervisor-failed"]


def test_deferred_supervisor_waits_for_exact_post_fork_activation(
    tmp_path: Path, control_root: Path,
) -> None:
    socket_path = control_root / "supervisor.sock"
    live, runtime = _live(tmp_path)
    activation = ProductionDistributedNodeActivationRequest(
        job_id=JOB,
        step_number=0,
        local_task_id=0,
        task_pid=900,
    )
    probe = _Connection(_canonical_request("probe"))
    activate = _Connection(_activation_request(activation))
    rank = ProductionDistributedNodeActivationRequest(
        job_id=JOB, step_number=0, local_task_id=1, task_pid=901
    )
    register = _Connection(_registration_request(rank))
    status = _Connection(_canonical_request("status"))
    finalize = _Connection(_canonical_request("finalize"))
    listener = _Listener([probe, activate, register, status, finalize])
    observed = []

    terminal = run_production_distributed_deferred_node_supervisor(
        run_id=RUN,
        job_id=JOB,
        node_name=NODE,
        activator=lambda value: (observed.append(value), live)[1],
        socket_path=socket_path,
        terminal_path=tmp_path / "terminal.json",
        failure_evidence_path=tmp_path / "failure.json",
        effective_uid=0,
        trusted_uid=os.getuid(),
        peer_uid_observer=lambda _: os.getuid(),
        listener_factory=lambda *_: (listener, (1, 2)),
        socket_cleaner=lambda *_: None,
    )

    waiting = _decode_status(bytes(probe.response))
    activated = decode_production_distributed_capture_record(
        bytes(activate.response)
    )
    ready = decode_production_distributed_capture_record(bytes(status.response))
    finalized = decode_production_distributed_capture_record(
        bytes(finalize.response)
    )
    assert waiting.state == "waiting"
    assert observed == [activation]
    assert activated == live.ready
    assert ready == live.ready
    assert runtime.registrations == [rank]
    assert bytes(register.response) == _canonical_request("rank-registered")
    assert finalized == terminal
    assert runtime.finalize_count == 1
    assert runtime.abort_reasons == []


def test_deferred_supervisor_retains_pre_capture_activation_failure(
    tmp_path: Path, control_root: Path,
) -> None:
    socket_path = control_root / "supervisor.sock"
    failure_path = tmp_path / "supervisor-failure-evidence.json"
    activation = ProductionDistributedNodeActivationRequest(
        job_id=JOB,
        step_number=0,
        local_task_id=0,
        task_pid=900,
    )
    connection = _Connection(_activation_request(activation))
    listener = _Listener([connection])

    def fail_activation(
        _: ProductionDistributedNodeActivationRequest,
    ) -> ProductionDistributedNodeLiveCapture:
        try:
            raise OSError("job cgroup is unavailable")
        except OSError as exc:
            raise RuntimeError("runtime activation failed") from exc

    with pytest.raises(
        ProductionDistributedNodeSupervisorLinuxError,
        match="deferred distributed node supervisor failed",
    ):
        run_production_distributed_deferred_node_supervisor(
            run_id=RUN,
            job_id=JOB,
            node_name=NODE,
            activator=fail_activation,
            socket_path=socket_path,
            terminal_path=tmp_path / "terminal.json",
            failure_evidence_path=failure_path,
            effective_uid=0,
            trusted_uid=os.getuid(),
            peer_uid_observer=lambda _: os.getuid(),
            listener_factory=lambda *_: (listener, (1, 2)),
            socket_cleaner=lambda *_: None,
        )

    evidence = json.loads(failure_path.read_bytes())
    assert evidence["schema_version"] == (
        "ambit.production-distributed-node-failure/v0.1"
    )
    assert evidence["stage"] == "supervisor-activation"
    assert evidence["reason_code"] == "supervisor-activation-failed"
    assert evidence["exception_type"] == "RuntimeError"
    assert evidence["detail"] == (
        "runtime activation failed; caused by OSError: "
        "job cgroup is unavailable"
    )
    assert failure_path.stat().st_mode & 0o777 == 0o600


def test_deferred_supervisor_rejects_nonleader_activation(
    tmp_path: Path, control_root: Path,
) -> None:
    socket_path = control_root / "supervisor.sock"
    connection = _Connection(
        _activation_request(
            ProductionDistributedNodeActivationRequest(
                job_id=JOB,
                step_number=0,
                local_task_id=1,
                task_pid=901,
            )
        )
    )
    listener = _Listener([connection])
    with pytest.raises(
        ProductionDistributedNodeSupervisorLinuxError,
        match="outside the frozen one-task node profile",
    ):
        run_production_distributed_deferred_node_supervisor(
            run_id=RUN,
            job_id=JOB,
            node_name=NODE,
            activator=lambda _: pytest.fail("activator must not run"),
            socket_path=socket_path,
            terminal_path=tmp_path / "terminal.json",
            failure_evidence_path=tmp_path / "failure.json",
            effective_uid=0,
            trusted_uid=os.getuid(),
            peer_uid_observer=lambda _: os.getuid(),
            listener_factory=lambda *_: (listener, (1, 2)),
            socket_cleaner=lambda *_: None,
        )


def test_request_refuses_non_socket_control_path(control_root: Path) -> None:
    control = control_root / "supervisor.sock"
    control.write_bytes(b"not a socket")
    control.chmod(0o600)
    with pytest.raises(
        ProductionDistributedNodeSupervisorLinuxError,
        match="socket is unsafe",
    ):
        request_production_distributed_node_supervisor(
            socket_path=control,
            action="status",
            expected_run_id=RUN,
            expected_job_id=JOB,
            expected_node_name=NODE,
            trusted_uid=os.getuid(),
        )
