from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_distributed_node_runtime_linux as runtime
from src.ambit.production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
)
from src.ambit.production_distributed_slurm_hook_helper import (
    ProductionSlurmHookSpool,
)
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from src.ambit.production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.production_snapshot_capture_linux import (
    ProductionSnapshotCaptureConfiguration,
)
from src.ambit.trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeTemplate,
)


NOW = datetime(2026, 10, 28, 0, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"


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
        run_id="distributed-runtime-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14270,
        expected_nodes=(NODE,),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _subject() -> ProductionRuntimeSubject:
    boot_id = "11111111-1111-4111-8111-111111111111"
    return ProductionRuntimeSubject(
        run_id="distributed-runtime-001",
        cluster_name="white-lion",
        job_id=14270,
        step_id="14270.0",
        node_name=NODE,
        boot_id=boot_id,
        pid=900,
        tgid=900,
        process_start_ticks=100,
        cgroup_path="/system.slice/slurm/job_14270/step_0",
        cgroup_id=200,
        executable_sha256="e" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=900,
            process_start_ticks=100,
        ),
    )


def _configuration(tmp_path: Path) -> ProductionEventStreamRuntimeConfiguration:
    return ProductionEventStreamRuntimeConfiguration(
        run_id="distributed-runtime-001",
        coordination_root=tmp_path / "node",
        cluster_name="white-lion",
        cgroup_root=Path("/sys/fs/cgroup"),
        cgroup_probe=Path("/opt/ambit/cgroup-probe"),
        runtime_identity=Path("/opt/ambit/runtime.pyz"),
        process_collector=Path("/opt/ambit/process"),
        process_bpf=Path("/opt/ambit/process.bpf.o"),
        filesystem_collector=Path("/opt/ambit/filesystem"),
        filesystem_bpf=Path("/opt/ambit/filesystem.bpf.o"),
        network_lifecycle_collector=Path("/opt/ambit/network-life"),
        network_lifecycle_bpf=Path("/opt/ambit/network-life.bpf.o"),
        network_connect_collector=Path("/opt/ambit/network-connect"),
        network_connect_bpf=Path("/opt/ambit/network-connect.bpf.o"),
        network_dns_collector=Path("/opt/ambit/network-dns"),
        network_dns_bpf=Path("/opt/ambit/network-dns.bpf.o"),
        dns_server_port=53,
        process_output_relative_path="runtime/process",
        filesystem_output_relative_path="runtime/filesystem",
        network_output_relative_path="runtime/network",
        readiness_timeout_seconds=30,
        stop_timeout_seconds=30,
    )


def _factory(tmp_path: Path, runtime_factory):
    step = tmp_path / "spool/job_14270/step_0"
    spool = ProductionSlurmHookSpool(
        root=tmp_path / "spool",
        step=step,
        registrations=step / "registrations",
        forks=step / "forks",
        subjects=step / "subjects",
        authorizations=step / "authorizations",
    )
    preconditions = tuple(
        (channel, tmp_path / f"{channel.value}.json")
        for channel in SensorChannel
    )
    return runtime.ProductionDistributedNodeRuntimeFactory(
        plan=_plan(),
        spool=spool,
        node_name=NODE,
        runtime_configuration=_configuration(tmp_path),
        executable_authority=TrustedExecutableAuthorityRuntimeTemplate(
            handoff_collector=Path("/opt/ambit/handoff.pyz"),
            successful_exec_collector=Path("/opt/ambit/successful-exec"),
            successful_exec_bpf=Path("/opt/ambit/successful-exec.bpf.o"),
            watched_mounts=(Path("/"),),
            trust_domain="white-lion-production",
            output_relative_path="executable-authority",
        ),
        implementation_paths=ProductionEventStreamImplementationPaths(
            "controls/process.json",
            "controls/filesystem.json",
            "controls/network.json",
        ),
        channel_preconditions=preconditions,
        activation_implementation=Path("/opt/ambit/daemon.pyz"),
        registration_path=step / "capture-ready.json",
        failure_path=step / "capture-failure.json",
        failure_evidence_path=step / "capture-failure-evidence.json",
        sealer=lambda _: pytest.fail("sealer is not invoked during activation"),
        expected_local_task_count=2,
        runtime_activator_factory=runtime_factory,
    )


def test_factory_binds_exact_subject_to_job_and_three_collectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    activator = SimpleNamespace(
        activate_process_job_scope=lambda subject: events.append(
            ("process", subject)
        ),
        activate_executable_authority_job_scope=lambda subject, template: events.append(
            ("executable-authority", subject, template)
        ),
        activate_filesystem_job_scope=lambda subject: events.append(
            ("filesystem", subject)
        ),
        activate_network_subject=lambda subject, **_kwargs: events.append(
            ("network", subject)
        ),
    )
    factory = _factory(tmp_path, lambda _: activator)
    marker = object()
    observed = {}
    monkeypatch.setattr(
        runtime,
        "load_production_slurm_hook_plan",
        lambda **_: (_plan(), "f" * 64),
    )
    monkeypatch.setattr(
        runtime,
        "load_production_slurm_task_subject",
        lambda **_: _subject(),
    )
    monkeypatch.setattr(
        runtime,
        "activate_production_distributed_seven_channel_runtime",
        lambda **kwargs: (
            kwargs["process_activator"](),
            kwargs["executable_authority_activator"](),
            kwargs["filesystem_activator"](),
            kwargs["network_activator"](),
            SimpleNamespace(channel_preconditions=()),
        )[-1],
    )

    def activate_node(**kwargs):
        observed.update(kwargs)
        kwargs["activator"]()
        return marker

    monkeypatch.setattr(
        runtime, "activate_production_distributed_node_capture", activate_node
    )
    result = factory(
        ProductionDistributedNodeActivationRequest(14270, 0, 0, 900)
    )

    assert result is marker
    assert observed["job_cgroup_path"] == Path(
        "/sys/fs/cgroup/system.slice/slurm/job_14270"
    )
    assert [event[0] for event in events] == [
        "process", "executable-authority", "filesystem", "network"
    ]
    assert all(event[1] == _subject() for event in events)


def test_factory_rejects_pid_not_bound_by_post_fork_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory = _factory(tmp_path, lambda _: pytest.fail("must not construct"))
    monkeypatch.setattr(
        runtime,
        "load_production_slurm_hook_plan",
        lambda **_: (_plan(), "f" * 64),
    )
    monkeypatch.setattr(
        runtime,
        "load_production_slurm_task_subject",
        lambda **_: _subject(),
    )
    with pytest.raises(
        runtime.ProductionDistributedNodeRuntimeLinuxError,
        match="PID disagrees",
    ):
        factory(ProductionDistributedNodeActivationRequest(14270, 0, 0, 901))


def test_factory_captures_live_snapshots_for_frozen_workload_before_streams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = []
    controls = tmp_path / "node"
    controls.mkdir(mode=0o700)
    snapshot_configuration = ProductionSnapshotCaptureConfiguration(
        coordination_root=controls,
        credential_capture_relative_path="snapshots/credential-context",
        credential_classification_relative_path="controls/classification.json",
        credential_configuration_relative_path="controls/credential-config.json",
        credential_implementation_relative_path="controls/credential-implementation.json",
        device_capture_relative_path="snapshots/device-accelerator",
        device_configuration_relative_path="controls/device-config.json",
        device_implementation_relative_path="controls/device-implementation.json",
        scontrol_path=Path("/usr/bin/scontrol"),
        scontrol_sha256="9" * 64,
    )
    factory = _factory(tmp_path, lambda _: SimpleNamespace(
        activate_process_job_scope=lambda subject: events.append("process"),
        activate_executable_authority_job_scope=lambda subject, template: events.append(
            "executable-authority"
        ),
        activate_filesystem_job_scope=lambda subject: events.append("filesystem"),
        activate_network_subject=lambda subject, **kwargs: events.append("network"),
    ))
    factory = runtime.ProductionDistributedNodeRuntimeFactory(
        **{
            **factory.__dict__,
            "workload_image_sha256": "1" * 64,
            "workload_command_argv_sha256": "2" * 64,
            "apptainer_executable_sha256": "3" * 64,
            "snapshot_configuration": snapshot_configuration,
            "snapshot_activator": lambda **kwargs: events.append((
                "snapshot", kwargs["ready"]
            )),
        }
    )
    monkeypatch.setattr(runtime, "load_production_slurm_hook_plan", lambda **_: (_plan(), "f" * 64))
    monkeypatch.setattr(runtime, "load_production_slurm_task_subject", lambda **_: _subject())
    monkeypatch.setattr(
        runtime,
        "activate_production_distributed_seven_channel_runtime",
        lambda **kwargs: (
            kwargs["process_activator"](),
            kwargs["executable_authority_activator"](),
            kwargs["filesystem_activator"](),
            kwargs["network_activator"](),
            SimpleNamespace(channel_preconditions=()),
        )[-1],
    )
    monkeypatch.setattr(
        runtime,
        "activate_production_distributed_node_capture",
        lambda **kwargs: kwargs["activator"](),
    )

    factory(ProductionDistributedNodeActivationRequest(14270, 0, 0, 900))

    assert events[0][0] == "snapshot"
    assert events[0][1].subject == _subject()
    assert events[0][1].sif_sha256 == "1" * 64
    assert events[1:] == [
        "process", "executable-authority", "filesystem", "network"
    ]
