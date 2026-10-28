from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.schemas.production_distributed_launch_configuration import (
    ProductionDistributedLaunchConfigurationValidationError,
    ProductionDistributedLaunchNodeConfiguration,
)
from src.ambit.storage.json_production_distributed_launch_configuration import (
    ProductionDistributedLaunchConfigurationDecodeError,
    decode_production_distributed_launch_node_configuration,
    encode_production_distributed_launch_node_configuration,
    write_production_distributed_launch_node_configuration,
)


def _configuration() -> ProductionDistributedLaunchNodeConfiguration:
    return ProductionDistributedLaunchNodeConfiguration(
        run_id="distributed-launch-001", job_id=14247, step_number=0,
        node_name="white-lion-node3", coordinator_address="10.0.0.1",
        coordinator_port=49491,
        coordinator_server_hostname="ambit-coordinator",
        certificate="/etc/ambit/node3.pem", certificate_sha256="a" * 64,
        private_key="/etc/ambit/node3.key", private_key_sha256="b" * 64,
        certificate_authority="/etc/ambit/ca.pem",
        certificate_authority_sha256="c" * 64,
        coordinator_certificate="/etc/ambit/coordinator.pem",
        coordinator_certificate_sha256="d" * 64,
        transport_implementation="/opt/ambit/launch.pyz",
        transport_implementation_sha256="e" * 64,
        readiness_timeout_seconds=30,
        authorization_timeout_seconds=60,
    )


def test_node_configuration_round_trips_canonically(tmp_path: Path) -> None:
    configuration = _configuration()
    payload = encode_production_distributed_launch_node_configuration(
        configuration
    )
    assert decode_production_distributed_launch_node_configuration(
        payload
    ) == configuration
    assert b'ambit.production-distributed-launch-configuration/v0.2' in payload
    assert b'"readiness_timeout_seconds":30' in payload
    assert b'"authorization_timeout_seconds":60' in payload
    destination = tmp_path / "node-transport.json"
    write_production_distributed_launch_node_configuration(
        destination, configuration
    )
    assert destination.read_bytes() == payload
    with pytest.raises(FileExistsError):
        write_production_distributed_launch_node_configuration(
            destination, configuration
        )


def test_node_configuration_refuses_dns_or_wildcard_coordinator() -> None:
    for address in ("white-lion-login", "0.0.0.0", "::"):
        with pytest.raises(
            ProductionDistributedLaunchConfigurationValidationError,
            match="address",
        ):
            ProductionDistributedLaunchNodeConfiguration(
                **{**_configuration().__dict__, "coordinator_address": address}
            )


def test_decoder_refuses_noncanonical_or_unknown_fields() -> None:
    payload = encode_production_distributed_launch_node_configuration(
        _configuration()
    )
    with pytest.raises(
        ProductionDistributedLaunchConfigurationDecodeError,
        match="noncanonical",
    ):
        decode_production_distributed_launch_node_configuration(
            payload.replace(b'"job_id":14247', b'"job_id": 14247')
        )
    with pytest.raises(
        ProductionDistributedLaunchConfigurationDecodeError,
        match="invalid",
    ):
        decode_production_distributed_launch_node_configuration(
            payload[:-2] + b',"extra":true}\n'
        )
