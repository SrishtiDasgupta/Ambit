from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from src.ambit.production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from src.ambit.schemas.production_distributed_node_service import (
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
    ProductionDistributedNodeServiceConfiguration,
    ProductionNativeSnapshotInputs,
)
from src.ambit.trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeTemplate,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_node_service import (
    ProductionDistributedNodeServiceDecodeError,
    decode_production_distributed_node_service_configuration,
    encode_production_distributed_node_service_configuration,
    write_production_distributed_node_service_configuration,
)


def configuration() -> ProductionDistributedNodeServiceConfiguration:
    runtime = ProductionEventStreamRuntimeConfiguration(
        run_id="distributed-service-001",
        coordination_root=Path("/var/lib/ambit/runtime/distributed-service-001"),
        cluster_name="white-lion",
        cgroup_root=Path("/sys/fs/cgroup"),
        cgroup_probe=Path("/opt/ambit/cgroup-probe"),
        runtime_identity=Path("/opt/ambit/runtime-identity.pyz"),
        process_collector=Path("/opt/ambit/process-collector"),
        process_bpf=Path("/opt/ambit/process.bpf.o"),
        filesystem_collector=Path("/opt/ambit/filesystem-collector"),
        filesystem_bpf=Path("/opt/ambit/filesystem.bpf.o"),
        network_lifecycle_collector=Path("/opt/ambit/network-lifecycle"),
        network_lifecycle_bpf=Path("/opt/ambit/network-lifecycle.bpf.o"),
        network_connect_collector=Path("/opt/ambit/network-connect"),
        network_connect_bpf=Path("/opt/ambit/network-connect.bpf.o"),
        network_dns_collector=Path("/opt/ambit/network-dns"),
        network_dns_bpf=Path("/opt/ambit/network-dns.bpf.o"),
        dns_server_port=53,
        process_output_relative_path="channels/process",
        filesystem_output_relative_path="channels/filesystem",
        network_output_relative_path="channels/network",
        readiness_timeout_seconds=30,
        stop_timeout_seconds=30,
    )
    return ProductionDistributedNodeServiceConfiguration(
        run_id="distributed-service-001",
        job_id=14300,
        step_number=0,
        node_name="white-lion-node3",
        coordination_root=Path("/run/ambit/distributed"),
        plan_sha256="a" * 64,
        service_executable=Path("/opt/ambit/distributed-launch-daemon.pyz"),
        service_executable_sha256="c" * 64,
        systemd_run=Path("/usr/bin/systemd-run"),
        systemd_run_sha256="d" * 64,
        systemctl=Path("/usr/bin/systemctl"),
        systemctl_sha256="e" * 64,
        activation_implementation=Path("/opt/ambit/activation.pyz"),
        activation_implementation_sha256="b" * 64,
        runtime=runtime,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "controls/process.json",
            "controls/filesystem.json",
            "controls/network.json",
        ),
        channel_preconditions=tuple(
            (channel, Path(f"/opt/ambit/preconditions/{channel.value}.json"))
            for channel in SensorChannel
        ),
        seal_destination=Path(
            "/var/lib/ambit/evidence/distributed-service-001/node3"
        ),
        expected_local_task_count=2,
        request_timeout_seconds=30,
    )


def snapshot_inputs() -> ProductionNativeSnapshotInputs:
    return ProductionNativeSnapshotInputs(
        credential_classification=Path("/opt/ambit/credential-classification.json"),
        credential_classification_sha256="3" * 64,
        credential_configuration=Path("/opt/ambit/credential-configuration.json"),
        credential_configuration_sha256="4" * 64,
        credential_implementation=Path("/opt/ambit/credential-implementation.json"),
        credential_implementation_sha256="5" * 64,
        device_configuration=Path("/opt/ambit/device-configuration.json"),
        device_configuration_sha256="6" * 64,
        device_implementation=Path("/opt/ambit/device-implementation.json"),
        device_implementation_sha256="7" * 64,
        scontrol=Path("/usr/bin/scontrol"),
        scontrol_sha256="8" * 64,
    )


def test_round_trips_exact_canonical_service_configuration() -> None:
    expected = configuration()
    payload = encode_production_distributed_node_service_configuration(expected)

    assert (
        decode_production_distributed_node_service_configuration(payload)
        == expected
    )
    assert payload.endswith(b"\n")


def test_v03_round_trips_frozen_workload_invocation() -> None:
    expected = ProductionDistributedNodeServiceConfiguration(
        **{
            **configuration().__dict__,
            "workload_image_sha256": "f" * 64,
            "workload_command_argv_sha256": "1" * 64,
            "apptainer_executable_sha256": "2" * 64,
            "schema_version": PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
        }
    )

    payload = encode_production_distributed_node_service_configuration(expected)

    assert decode_production_distributed_node_service_configuration(payload) == expected
    assert b'"schema_version":"ambit.production-distributed-node-service/v0.3"' in payload
    assert b'"workload_image_sha256"' in payload


def test_v04_round_trips_frozen_snapshot_inputs() -> None:
    expected = ProductionDistributedNodeServiceConfiguration(
        **{
            **configuration().__dict__,
            "workload_image_sha256": "f" * 64,
            "workload_command_argv_sha256": "1" * 64,
            "apptainer_executable_sha256": "2" * 64,
            "snapshot_inputs": snapshot_inputs(),
            "schema_version": PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
        }
    )

    payload = encode_production_distributed_node_service_configuration(expected)

    assert decode_production_distributed_node_service_configuration(payload) == expected
    assert b'"schema_version":"ambit.production-distributed-node-service/v0.4"' in payload
    assert b'"snapshot_inputs"' in payload


def test_v06_round_trips_exact_approved_invocation_sets() -> None:
    expected = ProductionDistributedNodeServiceConfiguration(
        **{
            **configuration().__dict__,
            "workload_image_sha256": "f" * 64,
            "workload_command_argv_sha256s": ("1" * 64, "2" * 64),
            "apptainer_executable_sha256s": ("3" * 64, "4" * 64),
            "snapshot_inputs": snapshot_inputs(),
            "schema_version": PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
        }
    )

    payload = encode_production_distributed_node_service_configuration(expected)

    assert decode_production_distributed_node_service_configuration(payload) == expected
    assert b'"schema_version":"ambit.production-distributed-node-service/v0.6"' in payload
    assert b'"workload_command_argv_sha256s"' in payload


def test_v07_round_trips_mandatory_executable_authority_template() -> None:
    expected = ProductionDistributedNodeServiceConfiguration(
        **{
            **configuration().__dict__,
            "workload_image_sha256": "f" * 64,
            "workload_command_argv_sha256s": ("1" * 64, "2" * 64),
            "apptainer_executable_sha256s": ("3" * 64, "4" * 64),
            "snapshot_inputs": snapshot_inputs(),
            "executable_authority": TrustedExecutableAuthorityRuntimeTemplate(
                handoff_collector=Path("/opt/ambit/handoff.pyz"),
                successful_exec_collector=Path("/opt/ambit/successful-exec"),
                successful_exec_bpf=Path("/opt/ambit/successful-exec.bpf.o"),
                watched_mounts=(Path("/"), Path("/nfshome")),
                trust_domain="white-lion-production",
                output_relative_path="executable-authority",
            ),
            "schema_version": PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
        }
    )

    payload = encode_production_distributed_node_service_configuration(expected)

    assert decode_production_distributed_node_service_configuration(payload) == expected
    assert b'"schema_version":"ambit.production-distributed-node-service/v0.7"' in payload
    assert b'"executable_authority"' in payload


def test_rejects_noncanonical_or_tampered_configuration() -> None:
    payload = encode_production_distributed_node_service_configuration(
        configuration()
    )
    with pytest.raises(ProductionDistributedNodeServiceDecodeError):
        decode_production_distributed_node_service_configuration(
            payload.replace(b'"job_id":14300', b'"job_id":0')
        )
    with pytest.raises(ProductionDistributedNodeServiceDecodeError):
        decode_production_distributed_node_service_configuration(
            payload.replace(b',"job_id":14300', b', "job_id":14300')
        )


def test_writer_is_write_once(tmp_path: Path) -> None:
    destination = tmp_path / "node-service.json"
    write_production_distributed_node_service_configuration(
        destination, configuration()
    )
    assert destination.read_bytes() == (
        encode_production_distributed_node_service_configuration(configuration())
    )
    with pytest.raises(FileExistsError):
        write_production_distributed_node_service_configuration(
            destination, configuration()
        )
