from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeSession
from src.ambit.filesystem_channel_runtime_linux import (
    FilesystemChannelLinuxCollectorHandle,
)
from src.ambit.network_channel_capture import NetworkChannelComponentRole
from src.ambit.network_channel_runtime import NetworkChannelRuntimeSession
from src.ambit.network_channel_runtime_linux import NetworkChannelLinuxCollectorHandle
from src.ambit.process_channel_runtime import ProcessChannelRuntimeSession
from src.ambit.process_channel_runtime_linux import ProcessChannelLinuxCollectorHandle
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamActivationLinuxError,
    ProductionEventStreamImplementationPaths,
    build_production_event_stream_activations,
)
from src.ambit.production_event_stream_precondition import (
    ProductionEventStreamPreconditionError,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


RUN_ID = "production-lifecycle-20261015-001"
CGROUP = Path("/sys/fs/cgroup/job_1/step_0")


class FakeProcess:
    def __init__(self, pid: int, returncode: int | None = None) -> None:
        self.pid = pid
        self.returncode = returncode

    def poll(self) -> int | None:
        return self.returncode


def controls() -> ProductionEventStreamImplementationPaths:
    return ProductionEventStreamImplementationPaths(
        process="controls/process/implementation.json",
        filesystem="controls/filesystem/implementation.json",
        network="controls/network/implementation.json",
    )


def sessions(tmp_path: Path):
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    partials = {}
    for name in ("process", "filesystem", "network"):
        partial = root / "channels" / f".{name}.partial"
        partial.mkdir(parents=True, mode=0o700)
        partial.joinpath("runtime-provenance.json").write_bytes(
            f'{{"channel":"{name}"}}\n'.encode()
        )
        partials[name] = partial

    process = ProcessChannelRuntimeSession(
        configuration=SimpleNamespace(
            run_id=RUN_ID,
            target_cgroup=CGROUP,
            target_cgroup_id=42,
        ),
        system=SimpleNamespace(),
        partial_directory=partials["process"],
        handle=ProcessChannelLinuxCollectorHandle(FakeProcess(101), None),
    )
    filesystem = FilesystemChannelRuntimeSession(
        configuration=SimpleNamespace(
            run_id=RUN_ID,
            target_cgroup=CGROUP,
            target_cgroup_id=42,
        ),
        system=SimpleNamespace(),
        partial_directory=partials["filesystem"],
        handle=FilesystemChannelLinuxCollectorHandle(FakeProcess(102), None),
    )
    network = NetworkChannelRuntimeSession(
        configuration=SimpleNamespace(
            run_id=RUN_ID,
            target_cgroup=CGROUP,
            context=SimpleNamespace(target_cgroup_id=42),
        ),
        system=SimpleNamespace(),
        partial_directory=partials["network"],
        handles=[
            (
                NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
                NetworkChannelLinuxCollectorHandle(
                    NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
                    FakeProcess(103),
                    None,
                ),
            ),
            (
                NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN,
                NetworkChannelLinuxCollectorHandle(
                    NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN,
                    FakeProcess(104),
                    None,
                ),
            ),
            (
                NetworkChannelComponentRole.DNS,
                NetworkChannelLinuxCollectorHandle(
                    NetworkChannelComponentRole.DNS,
                    FakeProcess(105),
                    None,
                ),
            ),
        ],
    )
    return root, process, filesystem, network


def observer(pid: int) -> tuple[int, str]:
    return pid + 1000, f"{pid:064x}"


def test_builds_exact_activations_from_owned_live_linux_handles(
    tmp_path: Path,
) -> None:
    root, process, filesystem, network = sessions(tmp_path)

    result = build_production_event_stream_activations(
        coordination_root=root,
        process_session=process,
        filesystem_session=filesystem,
        network_session=network,
        implementation_paths=controls(),
        process_observer=observer,
    )

    assert tuple(item.channel for item in result) == (
        SensorChannel.PROCESS_LIFECYCLE,
        SensorChannel.FILESYSTEM,
        SensorChannel.NETWORK_SERVICE,
    )
    assert tuple(item.role for item in result.process.collectors) == ("collector",)
    assert tuple(item.role for item in result.network.collectors) == (
        "socket-lifecycle-transfer-collector",
        "socket-connect-shutdown-collector",
        "dns-collector",
    )
    assert result.filesystem.collectors[0].pid == 102
    assert result.network.collectors[-1].process_start_ticks == 1105
    assert result.process.runtime_provenance_relative_path == (
        "channels/.process.partial/runtime-provenance.json"
    )


def test_builds_job_process_and_exact_rank_filesystem_network_scopes(
    tmp_path: Path,
) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    job = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14456")
    rank = job / "step_0/user/task_0"
    process.configuration.target_cgroup = job
    process.configuration.target_cgroup_id = 900
    filesystem.configuration.target_cgroup = rank
    filesystem.configuration.target_cgroup_id = 901
    network.configuration.target_cgroup = rank
    network.configuration.context.target_cgroup_id = 901

    result = build_production_event_stream_activations(
        coordination_root=root,
        process_session=process,
        filesystem_session=filesystem,
        network_session=network,
        implementation_paths=controls(),
        process_observer=observer,
    )

    assert (result.process.target_cgroup_path, result.process.target_cgroup_id) == (
        job,
        900,
    )
    assert (
        result.filesystem.target_cgroup_path,
        result.filesystem.target_cgroup_id,
    ) == (rank, 901)
    assert (result.network.target_cgroup_path, result.network.target_cgroup_id) == (
        rank,
        901,
    )


def test_builds_job_process_filesystem_and_exact_rank_network_scopes(
    tmp_path: Path,
) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    job = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14456")
    rank = job / "step_0/user/task_0"
    process.configuration.target_cgroup = job
    process.configuration.target_cgroup_id = 900
    filesystem.configuration.target_cgroup = job
    filesystem.configuration.target_cgroup_id = 900
    network.configuration.target_cgroup = rank
    network.configuration.context.target_cgroup_id = 901

    result = build_production_event_stream_activations(
        coordination_root=root,
        process_session=process,
        filesystem_session=filesystem,
        network_session=network,
        implementation_paths=controls(),
        process_observer=observer,
    )

    assert (result.process.target_cgroup_path, result.process.target_cgroup_id) == (
        job,
        900,
    )
    assert (
        result.filesystem.target_cgroup_path,
        result.filesystem.target_cgroup_id,
    ) == (job, 900)
    assert (result.network.target_cgroup_path, result.network.target_cgroup_id) == (
        rank,
        901,
    )


def test_rejects_mixed_target_cgroups(tmp_path: Path) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    filesystem.configuration.target_cgroup_id = 43

    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="compatible target cgroups",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=observer,
        )


def test_rejects_unrelated_mixed_target_cgroups(tmp_path: Path) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    process.configuration.target_cgroup = Path(
        "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14456"
    )
    process.configuration.target_cgroup_id = 900
    filesystem.configuration.target_cgroup = Path(
        "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14457/step_0/user/task_0"
    )
    filesystem.configuration.target_cgroup_id = 901
    network.configuration.target_cgroup = filesystem.configuration.target_cgroup
    network.configuration.context.target_cgroup_id = 901

    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="compatible target cgroups",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=observer,
        )


def test_rejects_reordered_network_handles(tmp_path: Path) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    network.handles[0], network.handles[1] = network.handles[1], network.handles[0]

    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="network collector order",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=observer,
        )


def test_rejects_exited_or_terminal_session(tmp_path: Path) -> None:
    root, process, filesystem, network = sessions(tmp_path)
    process.handle.process.returncode = 1

    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="not live",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=observer,
        )


def test_preserves_the_host_identity_observation_failure(tmp_path: Path) -> None:
    root, process, filesystem, network = sessions(tmp_path)

    def unavailable(_: int) -> tuple[int, str]:
        raise ProductionEventStreamPreconditionError(
            "collector executable is unavailable"
        )

    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="collector identity is unavailable: collector executable is unavailable",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=unavailable,
        )

    process.handle.process.returncode = None
    process._finished = True
    with pytest.raises(
        ProductionEventStreamActivationLinuxError,
        match="already terminal",
    ):
        build_production_event_stream_activations(
            coordination_root=root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=controls(),
            process_observer=observer,
        )
