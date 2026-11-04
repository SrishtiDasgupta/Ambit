from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_event_stream_runtime_linux import (
    PRODUCTION_NETWORK_RING_CAPACITY_BYTES_V01,
    ProductionEventStreamRuntimeConfiguration,
    ProductionEventStreamRuntimeLinuxError,
    ProductionEventStreamRuntimeActivator,
    ProductionNetworkRuntimeInputs,
)
from src.ambit.network_channel_runtime import NetworkChannelDnsSubject
from src.ambit.schemas.network_sensor_records import (
    NETWORK_CAPTURE_CONTRACT_V02,
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.production_workload_barrier import ProductionWorkloadReady


RUN_ID = "production-lifecycle-20261015-001"


def test_production_network_ring_capacity_covers_bursty_hpc_transfer() -> None:
    assert PRODUCTION_NETWORK_RING_CAPACITY_BYTES_V01 == 4_194_304


def ready() -> ProductionWorkloadReady:
    boot_id = "292742ba-1227-4ef5-972e-12856c2032cd"
    subject = ProductionRuntimeSubject(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id=boot_id,
        pid=444,
        tgid=444,
        process_start_ticks=555,
        cgroup_path="/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0",
        cgroup_id=777,
        executable_sha256="1" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=444,
            process_start_ticks=555,
        ),
    )
    return ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce="2" * 64,
        created_at_utc=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        subject=subject,
        sif_sha256="3" * 64,
        command_argv_sha256="4" * 64,
    )


def configuration(tmp_path: Path) -> ProductionEventStreamRuntimeConfiguration:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    cgroup_root = tmp_path / "cgroup"
    target = cgroup_root / "system.slice/slurmstepd.scope/job_14156/step_0/user/task_0"
    target.mkdir(parents=True)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    paths = {}
    for name in (
        "cgroup-probe",
        "runtime-python",
        "process-collector",
        "process.bpf.o",
        "filesystem-collector",
        "filesystem.bpf.o",
        "network-lifecycle-collector",
        "network-lifecycle.bpf.o",
        "network-connect-collector",
        "network-connect.bpf.o",
        "network-dns-collector",
        "network-dns.bpf.o",
    ):
        path = inputs / name
        path.write_bytes(name.encode("ascii"))
        paths[name] = path
    return ProductionEventStreamRuntimeConfiguration(
        run_id=RUN_ID,
        coordination_root=root,
        cluster_name="white-lion",
        cgroup_root=cgroup_root,
        cgroup_probe=paths["cgroup-probe"],
        runtime_identity=paths["runtime-python"],
        process_collector=paths["process-collector"],
        process_bpf=paths["process.bpf.o"],
        filesystem_collector=paths["filesystem-collector"],
        filesystem_bpf=paths["filesystem.bpf.o"],
        network_lifecycle_collector=paths["network-lifecycle-collector"],
        network_lifecycle_bpf=paths["network-lifecycle.bpf.o"],
        network_connect_collector=paths["network-connect-collector"],
        network_connect_bpf=paths["network-connect.bpf.o"],
        network_dns_collector=paths["network-dns-collector"],
        network_dns_bpf=paths["network-dns.bpf.o"],
        dns_server_port=5353,
        process_output_relative_path="runtime/process-native",
        filesystem_output_relative_path="runtime/filesystem-native",
        network_output_relative_path="runtime/network-native",
        readiness_timeout_seconds=10,
        stop_timeout_seconds=15,
    )


def network_inputs(configured: ProductionEventStreamRuntimeConfiguration, observed: ProductionWorkloadReady) -> ProductionNetworkRuntimeInputs:
    target = configured.cgroup_root / observed.subject.cgroup_path.lstrip("/")
    context = NetworkSensorContext(
        sensor_instance_id="network-sensor:11111111-1111-4111-8111-111111111111",
        cluster_name=observed.subject.cluster_name,
        node_name=observed.subject.node_name,
        collector_pid=999,
        collector_euid=0,
        boot_id=observed.subject.boot_id,
        sensor_name="ambit-network-channel",
        sensor_version="0.1",
        sensor_binary_sha256="5" * 64,
        kernel_release="5.15.0",
        btf_sha256="6" * 64,
        capture_contract=NETWORK_CAPTURE_CONTRACT_V02,
        scope_type=NetworkSensorScopeType.CGROUP_V2,
        scope_match=NetworkSensorScopeMatch.EXACT,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        maximum_name_bytes=253,
        maximum_unix_address_bytes=108,
        target_cgroup_id=observed.subject.cgroup_id,
        target_cgroup_path=str(target),
        started_at_utc=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        started_boot_ns=100,
    )
    subject = NetworkChannelDnsSubject(
        pid=observed.subject.pid,
        tgid=observed.subject.tgid,
        uid=1000,
        gid=1000,
        comm="ambit-productio",
        network_namespace_inode=4026531840,
        server_port=configured.dns_server_port,
        process_start_ticks=observed.subject.process_start_ticks,
    )
    return ProductionNetworkRuntimeInputs(context=context, dns_subject=subject)


def test_runtime_activator_constructs_three_exact_ready_scope_configurations(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    observed = ready()
    calls: list[tuple[str, object, object]] = []
    sentinels = {"process": object(), "filesystem": object(), "network": object()}

    def process_activate(value, *, system):
        calls.append(("process", value, system))
        return sentinels["process"]

    def filesystem_activate(value, *, system):
        calls.append(("filesystem", value, system))
        return sentinels["filesystem"]

    def network_activate(value, *, system):
        calls.append(("network", value, system))
        return sentinels["network"]

    activator = ProductionEventStreamRuntimeActivator(
        configured,
        process_system=object(),
        filesystem_system=object(),
        network_system=object(),
        process_activation=process_activate,
        filesystem_activation=filesystem_activate,
        network_activation=network_activate,
        network_input_observer=network_inputs,
    )

    assert activator.activate_process(observed) is sentinels["process"]
    assert activator.activate_filesystem(observed) is sentinels["filesystem"]
    assert activator.activate_network(observed) is sentinels["network"]
    target = configured.cgroup_root / observed.subject.cgroup_path.lstrip("/")
    process_config = calls[0][1]
    filesystem_config = calls[1][1]
    network_config = calls[2][1]
    assert process_config.run_id == filesystem_config.run_id == network_config.run_id == RUN_ID
    assert process_config.target_cgroup == filesystem_config.target_cgroup == network_config.target_cgroup == target
    assert process_config.target_cgroup_id == filesystem_config.target_cgroup_id == observed.subject.cgroup_id
    assert network_config.context.target_cgroup_id == observed.subject.cgroup_id
    assert network_config.dns_subject.pid == observed.subject.pid
    assert network_config.dns_subject.server_port == 5353
    assert process_config.output_directory == configured.coordination_root / "runtime/process-native"
    assert filesystem_config.output_directory == configured.coordination_root / "runtime/filesystem-native"
    assert network_config.output_directory == configured.coordination_root / "runtime/network-native"
    assert (configured.coordination_root / "runtime").stat().st_mode & 0o777 == 0o700


def test_runtime_activator_accepts_exact_slurm_subject_without_gate_wrapper(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    observed = ready()
    calls: list[tuple[str, object]] = []
    sentinels = {"process": object(), "filesystem": object(), "network": object()}

    activator = ProductionEventStreamRuntimeActivator(
        configured,
        process_system=object(),
        filesystem_system=object(),
        network_system=object(),
        process_activation=lambda value, *, system: (
            calls.append(("process", value)), sentinels["process"]
        )[1],
        filesystem_activation=lambda value, *, system: (
            calls.append(("filesystem", value)), sentinels["filesystem"]
        )[1],
        network_activation=lambda value, *, system: (
            calls.append(("network", value)), sentinels["network"]
        )[1],
        network_subject_input_observer=lambda value, subject: network_inputs(
            value, observed
        ),
    )

    assert (
        activator.activate_process_subject(observed.subject)
        is sentinels["process"]
    )
    assert (
        activator.activate_filesystem_subject(observed.subject)
        is sentinels["filesystem"]
    )
    assert (
        activator.activate_network_subject(observed.subject)
        is sentinels["network"]
    )
    assert [label for label, _ in calls] == [
        "process", "filesystem", "network"
    ]
    assert all(
        value.target_cgroup_id == observed.subject.cgroup_id
        for _, value in calls
    )


def test_process_runtime_can_cover_the_exact_job_cgroup_for_all_step_ranks(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    observed = ready()
    calls = []
    job_scope = configured.cgroup_root / "system.slice/slurmstepd.scope/job_14156"
    process_system = type(
        "ProcessSystem",
        (),
        {"cgroup_id": staticmethod(lambda path: 991 if path == job_scope else 0)},
    )()
    activator = ProductionEventStreamRuntimeActivator(
        configured,
        process_system=process_system,
        filesystem_system=object(),
        network_system=object(),
        process_activation=lambda value, *, system: (calls.append(value), object())[1],
        filesystem_activation=lambda value, *, system: object(),
        network_activation=lambda value, *, system: object(),
        network_input_observer=network_inputs,
    )

    activator.activate_process_job_scope(observed.subject)

    assert len(calls) == 1
    assert calls[0].target_cgroup == job_scope
    assert calls[0].target_cgroup_id == 991


def test_filesystem_runtime_can_cover_the_exact_job_cgroup_for_all_step_ranks(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    observed = ready()
    calls = []
    job_scope = configured.cgroup_root / "system.slice/slurmstepd.scope/job_14156"
    filesystem_system = type(
        "FilesystemSystem",
        (),
        {"cgroup_id": staticmethod(lambda path: 992 if path == job_scope else 0)},
    )()
    activator = ProductionEventStreamRuntimeActivator(
        configured,
        process_system=object(),
        filesystem_system=filesystem_system,
        network_system=object(),
        process_activation=lambda value, *, system: object(),
        filesystem_activation=lambda value, *, system: (
            calls.append(value), object()
        )[1],
        network_activation=lambda value, *, system: object(),
        network_input_observer=network_inputs,
    )

    activator.activate_filesystem_job_scope(observed.subject)

    assert len(calls) == 1
    assert calls[0].target_cgroup == job_scope
    assert calls[0].target_cgroup_id == 992


def test_runtime_activator_rejects_ready_identity_or_unsafe_cgroup(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    activator = ProductionEventStreamRuntimeActivator(
        configured,
        process_system=object(),
        filesystem_system=object(),
        network_system=object(),
        process_activation=lambda value, *, system: object(),
        filesystem_activation=lambda value, *, system: object(),
        network_activation=lambda value, *, system: object(),
        network_input_observer=network_inputs,
    )
    other = ready()
    object.__setattr__(other, "run_id", "other-run")
    with pytest.raises(ProductionEventStreamRuntimeLinuxError, match="readiness disagrees"):
        activator.activate_process(other)

    target = configured.cgroup_root / ready().subject.cgroup_path.lstrip("/")
    target.rmdir()
    target.symlink_to(tmp_path)
    with pytest.raises(ProductionEventStreamRuntimeLinuxError, match="target cgroup"):
        activator.activate_process(ready())


def test_runtime_configuration_rejects_overlapping_outputs(tmp_path: Path) -> None:
    configured = configuration(tmp_path)
    with pytest.raises(ProductionEventStreamRuntimeLinuxError, match="distinct"):
        ProductionEventStreamRuntimeConfiguration(
            **{
                **configured.__dict__,
                "filesystem_output_relative_path": configured.process_output_relative_path,
            }
        )
