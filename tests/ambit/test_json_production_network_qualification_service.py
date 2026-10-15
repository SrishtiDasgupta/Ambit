from __future__ import annotations

import os

import pytest

from src.ambit.schemas.production_network_qualification_service import (
    PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01,
    ProductionNetworkQualificationServiceResult,
    ProductionNetworkQualificationServiceValidationError,
)
from src.ambit.storage.json_production_network_qualification_service import (
    ProductionNetworkQualificationServiceAlreadyExistsError,
    ProductionNetworkQualificationServiceDecodeError,
    decode_production_network_qualification_service_result,
    encode_production_network_qualification_service_result,
    production_network_qualification_service_result_sha256,
    read_production_network_qualification_service_result,
    write_production_network_qualification_service_result,
)


def result() -> ProductionNetworkQualificationServiceResult:
    return ProductionNetworkQualificationServiceResult(
        bind_address="127.0.0.1",
        dns_server_port=53001,
        tcp_server_port=43001,
        dns_requests=1,
        tcp_connections=1,
        dns_query_sha256="a" * 64,
        dns_response_sha256="b" * 64,
    )


def test_service_result_has_one_canonical_encoding_and_digest() -> None:
    payload = encode_production_network_qualification_service_result(result())

    assert payload == (
        b'{"bind_address":"127.0.0.1","dns_query_sha256":"'
        + b"a" * 64
        + b'","dns_requests":1,"dns_response_sha256":"'
        + b"b" * 64
        + b'","dns_server_port":53001,"schema_version":"ambit.production-network-qualification-service/v0.1","tcp_connections":1,"tcp_server_port":43001}\n'
    )
    assert decode_production_network_qualification_service_result(payload) == result()
    assert len(production_network_qualification_service_result_sha256(result())) == 64
    assert PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01 in payload.decode()


def test_service_result_rejects_noncanonical_or_unknown_fields() -> None:
    payload = encode_production_network_qualification_service_result(result())

    with pytest.raises(ProductionNetworkQualificationServiceDecodeError):
        decode_production_network_qualification_service_result(payload[:-1] + b" \n")
    with pytest.raises(ProductionNetworkQualificationServiceDecodeError):
        decode_production_network_qualification_service_result(
            payload[:-2] + b',"unknown":true}\n'
        )


def test_service_result_is_write_once_private_and_replayed(tmp_path) -> None:
    path = tmp_path / "network-qualification-service.json"

    write_production_network_qualification_service_result(path, result())

    assert read_production_network_qualification_service_result(path) == result()
    assert os.stat(path).st_mode & 0o777 == 0o600
    with pytest.raises(ProductionNetworkQualificationServiceAlreadyExistsError):
        write_production_network_qualification_service_result(path, result())

    link = tmp_path / "network-qualification-service-link.json"
    link.symlink_to(path)
    with pytest.raises(ProductionNetworkQualificationServiceDecodeError):
        read_production_network_qualification_service_result(link)


@pytest.mark.parametrize("dns_requests", [0, True])
def test_service_result_validation_rejects_invalid_counts(
    dns_requests: object,
) -> None:
    with pytest.raises(
        ProductionNetworkQualificationServiceValidationError,
        match="counts",
    ):
        ProductionNetworkQualificationServiceResult(
            bind_address="127.0.0.1",
            dns_server_port=53001,
            tcp_server_port=43001,
            dns_requests=dns_requests,  # type: ignore[arg-type]
            tcp_connections=1,
            dns_query_sha256="a" * 64,
            dns_response_sha256="b" * 64,
        )
