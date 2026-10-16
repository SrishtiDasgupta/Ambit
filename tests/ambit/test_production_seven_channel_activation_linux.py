from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit.production_seven_channel_activation_linux as activation_linux
from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeSession
from src.ambit.network_channel_runtime import NetworkChannelRuntimeSession
from src.ambit.process_channel_runtime import ProcessChannelRuntimeSession
from src.ambit.production_apptainer_launcher_linux import (
    ProductionApptainerLaunch,
    ProductionApptainerLaunchRequest,
)
from src.ambit.production_apptainer_precondition import (
    ProductionApptainerPreconditionActivation,
)
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from src.ambit.production_seven_channel_activation_linux import (
    ProductionSevenChannelActivationLinuxError,
    ProductionSevenChannelActivationRequest,
    activate_production_seven_channel_lifecycle,
    activate_production_seven_channel_native_lifecycle,
    await_production_workload_ready,
)
from src.ambit.production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from src.ambit.production_slurm_precondition import (
    ProductionSlurmPreconditionActivation,
)
from src.ambit.production_snapshot_capture_linux import (
    ProductionSnapshotActivations,
    ProductionSnapshotCaptureConfiguration,
)
from src.ambit.production_snapshot_precondition import (
    ProductionSnapshotPreconditionActivation,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    derive_command_argv_sha256,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_workload_barrier import (
    read_production_workload_ready,
    write_production_workload_ready,
)


RUN_ID = "production-lifecycle-20261015-001"
NONCE = "1" * 64
SIF_SHA256 = "2" * 64
COMMAND = ("/opt/ambit/workload", "--one")


class FakeProcess:
    pid = 90

    def __init__(self) -> None:
        self.returncode: int | None = None
        self.terminated = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0 if self.returncode is None else self.returncode

    def kill(self) -> None:
        self.returncode = -9


class _Session:
    def __init__(self, label: str, order: list[str]) -> None:
        self.label = label
        self.order = order
        self.active = True
        self.fail_abort = False

    @property
    def is_active(self) -> bool:
        return self.active

    def abort(self, reason: str) -> None:
        assert reason == "seven-channel-activation-failed"
        self.order.append(self.label)
        self.active = False
        if self.fail_abort:
            raise RuntimeError(f"{self.label} abort failed")


class FakeProcessSession(_Session, ProcessChannelRuntimeSession):
    pass


class FakeFilesystemSession(_Session, FilesystemChannelRuntimeSession):
    pass


class FakeNetworkSession(_Session, NetworkChannelRuntimeSession):
    pass


def subject() -> ProductionRuntimeSubject:
    boot_id = "292742ba-1227-4ef5-972e-12856c2032cd"
    return ProductionRuntimeSubject(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id=boot_id,
        pid=1234,
        tgid=1234,
        process_start_ticks=9001,
        cgroup_id=115188,
        cgroup_path="/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0",
        executable_sha256="3" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=1234,
            process_start_ticks=9001,
        ),
    )


def ready() -> ProductionWorkloadReady:
    return ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce=NONCE,
        created_at_utc=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        subject=subject(),
        sif_sha256=SIF_SHA256,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
    )


def launch_request(tmp_path: Path) -> ProductionApptainerLaunchRequest:
    barrier = tmp_path.parent / f"{tmp_path.name}-barrier"
    barrier.mkdir(exist_ok=True)
    barrier.chmod(0o700)
    return ProductionApptainerLaunchRequest(
        coordination_root=tmp_path,
        barrier_root=barrier,
        run_id=RUN_ID,
        nonce=NONCE,
        cluster_name="white-lion",
        apptainer_path=tmp_path / "apptainer",
        apptainer_sha256="4" * 64,
        sif_path=tmp_path / "image.sif",
        sif_sha256=SIF_SHA256,
        gate_path=tmp_path / "gate",
        gate_sha256="5" * 64,
        execution_uid=os.getuid(),
        execution_gid=os.getgid(),
        command_argv=COMMAND,
        runtime_options=("--containall",),
        live_relative_path="live/apptainer",
        configuration_relative_path="controls/apptainer/configuration.json",
        implementation_manifest_relative_path="controls/apptainer/implementation.json",
    )


def snapshot_configuration(tmp_path: Path) -> ProductionSnapshotCaptureConfiguration:
    return ProductionSnapshotCaptureConfiguration(
        coordination_root=tmp_path,
        credential_capture_relative_path="live/credential",
        credential_classification_relative_path="controls/credential/classification.json",
        credential_configuration_relative_path="controls/credential/configuration.json",
        credential_implementation_relative_path="controls/credential/implementation.json",
        device_capture_relative_path="live/device",
        device_configuration_relative_path="controls/device/configuration.json",
        device_implementation_relative_path="controls/device/implementation.json",
        scontrol_path=Path("/usr/bin/scontrol"),
        scontrol_sha256="6" * 64,
    )


def snapshots() -> ProductionSnapshotActivations:
    return ProductionSnapshotActivations(
        credential=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.CREDENTIAL_CONTEXT,
            capture_relative_path="live/credential",
            configuration_relative_path="controls/credential/configuration.json",
            implementation_manifest_relative_path="controls/credential/implementation.json",
        ),
        device=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.DEVICE_ACCELERATOR,
            capture_relative_path="live/device",
            configuration_relative_path="controls/device/configuration.json",
            implementation_manifest_relative_path="controls/device/implementation.json",
        ),
    )


def request(tmp_path: Path) -> ProductionSevenChannelActivationRequest:
    return ProductionSevenChannelActivationRequest(
        launch=launch_request(tmp_path),
        snapshot=snapshot_configuration(tmp_path),
        slurm=ProductionSlurmPreconditionActivation(
            live_relative_path="live/slurm",
            configuration_relative_path="controls/slurm/configuration.json",
            implementation_manifest_relative_path="controls/slurm/implementation.json",
            scontrol_path=Path("/usr/bin/scontrol"),
            scontrol_sha256="6" * 64,
            collector_host="white-lion-node3",
            timeout_seconds=10,
        ),
        event_stream_implementation_paths=ProductionEventStreamImplementationPaths(
            process="controls/process/implementation.json",
            filesystem="controls/filesystem/implementation.json",
            network="controls/network/implementation.json",
        ),
        verifier_implementation_sha256=tuple(
            (channel, f"{index + 1:x}" * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        readiness_timeout_seconds=10,
    )


def launched(
    process: FakeProcess,
    configured: ProductionApptainerLaunchRequest,
) -> ProductionApptainerLaunch:
    return ProductionApptainerLaunch(
        process=process,
        activation=ProductionApptainerPreconditionActivation(
            live_relative_path=configured.live_relative_path,
            configuration_relative_path=configured.configuration_relative_path,
            implementation_manifest_relative_path=(
                configured.implementation_manifest_relative_path
            ),
            apptainer_path=configured.apptainer_path,
            apptainer_sha256=configured.apptainer_sha256,
            sif_path=configured.sif_path,
            sif_sha256=configured.sif_sha256,
            barrier_root=configured.barrier_root,
            gate_path=configured.gate_path,
            gate_sha256=configured.gate_sha256,
            launcher_pid=process.pid,
            launcher_process_start_ticks=88,
            launch_argv=(
                str(configured.apptainer_path),
                "exec",
                *configured.runtime_options,
                str(configured.sif_path),
                str(configured.gate_path),
                "--",
            ),
            runtime_options=configured.runtime_options,
        ),
        barrier_root=configured.barrier_root,
        launch_record_path=configured.coordination_root / "apptainer-launch.json",
        stdout_path=configured.coordination_root / "apptainer-launch.stdout",
        stderr_path=configured.coordination_root / "apptainer-launch.stderr",
    )


def test_activation_builds_one_live_ownership_set_in_start_order(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    order: list[str] = []
    process_session = FakeProcessSession("process", order)
    filesystem_session = FakeFilesystemSession("filesystem", order)
    network_session = FakeNetworkSession("network", order)
    started: list[str] = []

    live = activate_production_seven_channel_lifecycle(
        configured,
        launcher=lambda value: launched(process, value),
        ready_waiter=lambda **kwargs: ready(),
        process_activator=lambda value: (started.append("process"), process_session)[1],
        filesystem_activator=lambda value: (started.append("filesystem"), filesystem_session)[1],
        network_activator=lambda value: (started.append("network"), network_session)[1],
        snapshot_capture=lambda **kwargs: snapshots(),
    )

    assert started == ["process", "filesystem", "network"]
    assert order == []
    assert live.ready == ready()
    assert live.process_session is process_session
    assert live.filesystem_session is filesystem_session
    assert live.network_session is network_session
    assert live.apptainer_launch.process is process
    assert live.snapshots == snapshots()
    assert live.slurm == configured.slurm


def test_snapshot_failure_aborts_collectors_in_reverse_order_and_child(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    order: list[str] = []

    with pytest.raises(
        ProductionSevenChannelActivationLinuxError,
        match="activation transaction failed",
    ) as captured:
        activate_production_seven_channel_lifecycle(
            configured,
            launcher=lambda value: launched(process, value),
            ready_waiter=lambda **kwargs: ready(),
            process_activator=lambda value: FakeProcessSession("process", order),
            filesystem_activator=lambda value: FakeFilesystemSession("filesystem", order),
            network_activator=lambda value: FakeNetworkSession("network", order),
            snapshot_capture=lambda **kwargs: (_ for _ in ()).throw(ValueError("bad snapshot")),
        )

    assert isinstance(captured.value.__cause__, ValueError)
    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True


def test_partial_collector_activation_cleans_only_owned_lifetimes(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    order: list[str] = []

    with pytest.raises(ProductionSevenChannelActivationLinuxError):
        activate_production_seven_channel_lifecycle(
            configured,
            launcher=lambda value: launched(process, value),
            ready_waiter=lambda **kwargs: ready(),
            process_activator=lambda value: FakeProcessSession("process", order),
            filesystem_activator=lambda value: (_ for _ in ()).throw(RuntimeError("fs failed")),
            network_activator=lambda value: (_ for _ in ()).throw(AssertionError("unreachable")),
            snapshot_capture=lambda **kwargs: (_ for _ in ()).throw(AssertionError("unreachable")),
        )

    assert order == ["process"]
    assert process.terminated is True


def test_cleanup_continues_and_reports_cleanup_failures(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    order: list[str] = []
    process_session = FakeProcessSession("process", order)
    filesystem_session = FakeFilesystemSession("filesystem", order)
    filesystem_session.fail_abort = True

    with pytest.raises(
        ProductionSevenChannelActivationLinuxError,
        match="cleanup failures: filesystem",
    ):
        activate_production_seven_channel_lifecycle(
            configured,
            launcher=lambda value: launched(process, value),
            ready_waiter=lambda **kwargs: ready(),
            process_activator=lambda value: process_session,
            filesystem_activator=lambda value: filesystem_session,
            network_activator=lambda value: (_ for _ in ()).throw(RuntimeError("network failed")),
            snapshot_capture=lambda **kwargs: snapshots(),
        )

    assert order == ["filesystem", "process"]
    assert process.terminated is True


def test_ready_wait_rejects_exit_timeout_and_identity_substitution(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    process = FakeProcess()
    times = iter((0.0, 0.0, 2.0))
    with pytest.raises(ProductionSevenChannelActivationLinuxError, match="timed out"):
        await_production_workload_ready(
            launch=launch_request(tmp_path),
            process=process,
            timeout_seconds=1,
            monotonic=lambda: next(times),
            sleep=lambda value: None,
        )

    process.returncode = 64
    with pytest.raises(ProductionSevenChannelActivationLinuxError, match="exited"):
        await_production_workload_ready(
            launch=launch_request(tmp_path),
            process=process,
            timeout_seconds=1,
        )

    process.returncode = None
    wrong = ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce="9" * 64,
        created_at_utc=ready().created_at_utc,
        subject=subject(),
        sif_sha256=SIF_SHA256,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
    )
    configured = launch_request(tmp_path)
    write_production_workload_ready(
        configured.barrier_root / "workload-ready.json", wrong
    )
    with pytest.raises(ProductionSevenChannelActivationLinuxError, match="disagrees"):
        await_production_workload_ready(
            launch=configured,
            process=process,
            timeout_seconds=1,
        )


def test_ready_wait_retains_an_exact_trusted_copy(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    configured = launch_request(tmp_path)
    expected = ready()
    write_production_workload_ready(
        configured.barrier_root / "workload-ready.json",
        expected,
    )

    observed = await_production_workload_ready(
        launch=configured,
        process=FakeProcess(),
        timeout_seconds=1,
    )

    assert observed == expected
    assert read_production_workload_ready(
        configured.coordination_root / "workload-ready.json"
    ) == expected
    assert (
        configured.coordination_root / "workload-ready.json"
    ).read_bytes() == (
        configured.barrier_root / "workload-ready.json"
    ).read_bytes()


def test_ready_wait_retries_one_transient_decode_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A post-publication filesystem observation must not release the child."""

    tmp_path.chmod(0o700)
    configured = launch_request(tmp_path)
    expected = ready()
    write_production_workload_ready(
        configured.barrier_root / "workload-ready.json",
        expected,
    )
    decode = activation_linux.decode_production_workload_ready
    attempts = 0

    def transient_decode(payload: bytes) -> ProductionWorkloadReady:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ValueError("transient filesystem observation")
        return decode(payload)

    monkeypatch.setattr(
        activation_linux, "decode_production_workload_ready", transient_decode
    )

    assert (
        await_production_workload_ready(
            launch=configured,
            process=FakeProcess(),
            timeout_seconds=1,
            sleep=lambda _: None,
        )
        == expected
    )
    assert attempts == 2


def test_native_entrypoint_wires_concrete_runtime_activator(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    order: list[str] = []
    sessions = (
        FakeProcessSession("process", order),
        FakeFilesystemSession("filesystem", order),
        FakeNetworkSession("network", order),
    )
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    artifacts = []
    for index in range(12):
        path = inputs / f"artifact-{index}"
        path.write_bytes(b"x")
        artifacts.append(path)
    runtime = ProductionEventStreamRuntimeConfiguration(
        run_id=RUN_ID,
        coordination_root=tmp_path,
        cluster_name="white-lion",
        cgroup_root=tmp_path / "cgroup",
        cgroup_probe=artifacts[0],
        runtime_identity=artifacts[1],
        process_collector=artifacts[2],
        process_bpf=artifacts[3],
        filesystem_collector=artifacts[4],
        filesystem_bpf=artifacts[5],
        network_lifecycle_collector=artifacts[6],
        network_lifecycle_bpf=artifacts[7],
        network_connect_collector=artifacts[8],
        network_connect_bpf=artifacts[9],
        network_dns_collector=artifacts[10],
        network_dns_bpf=artifacts[11],
        dns_server_port=5353,
        process_output_relative_path="runtime/process",
        filesystem_output_relative_path="runtime/filesystem",
        network_output_relative_path="runtime/network",
        readiness_timeout_seconds=10,
        stop_timeout_seconds=15,
    )

    class Runtimes:
        activate_process = lambda self, value: sessions[0]
        activate_filesystem = lambda self, value: sessions[1]
        activate_network = lambda self, value: sessions[2]

    live = activate_production_seven_channel_native_lifecycle(
        configured,
        runtime,
        runtime_activator_factory=lambda value: Runtimes(),
        launcher=lambda value: launched(process, value),
        ready_waiter=lambda **kwargs: ready(),
        snapshot_capture=lambda **kwargs: snapshots(),
    )

    assert live.process_session is sessions[0]
    assert live.filesystem_session is sessions[1]
    assert live.network_session is sessions[2]
