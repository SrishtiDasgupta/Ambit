"""Canonical write-once storage for qualification-service terminal truth."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from ..schemas.production_network_qualification_service import (
    PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01,
    ProductionNetworkQualificationServiceResult,
    ProductionNetworkQualificationServiceValidationError,
)


_FIELDS = {
    "schema_version",
    "bind_address",
    "dns_server_port",
    "tcp_server_port",
    "dns_requests",
    "tcp_connections",
    "dns_query_sha256",
    "dns_response_sha256",
}


class ProductionNetworkQualificationServiceDecodeError(ValueError):
    """Raised when service terminal truth is invalid or noncanonical."""


class ProductionNetworkQualificationServiceAlreadyExistsError(FileExistsError):
    """Raised when publication would replace existing terminal truth."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def encode_production_network_qualification_service_result(
    value: ProductionNetworkQualificationServiceResult,
) -> bytes:
    if not isinstance(value, ProductionNetworkQualificationServiceResult):
        raise TypeError(
            "value must be ProductionNetworkQualificationServiceResult"
        )
    return _canonical(
        {
            "schema_version": value.schema_version,
            "bind_address": value.bind_address,
            "dns_server_port": value.dns_server_port,
            "tcp_server_port": value.tcp_server_port,
            "dns_requests": value.dns_requests,
            "tcp_connections": value.tcp_connections,
            "dns_query_sha256": value.dns_query_sha256,
            "dns_response_sha256": value.dns_response_sha256,
        }
    )


def decode_production_network_qualification_service_result(
    payload: bytes,
) -> ProductionNetworkQualificationServiceResult:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _FIELDS:
            raise ValueError("fields")
        if (
            document["schema_version"]
            != PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01
        ):
            raise ValueError("schema")
        result = ProductionNetworkQualificationServiceResult(
            bind_address=document["bind_address"],
            dns_server_port=document["dns_server_port"],
            tcp_server_port=document["tcp_server_port"],
            dns_requests=document["dns_requests"],
            tcp_connections=document["tcp_connections"],
            dns_query_sha256=document["dns_query_sha256"],
            dns_response_sha256=document["dns_response_sha256"],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionNetworkQualificationServiceValidationError,
    ) as exc:
        raise ProductionNetworkQualificationServiceDecodeError(
            "production network qualification service result is invalid"
        ) from exc
    if encode_production_network_qualification_service_result(result) != payload:
        raise ProductionNetworkQualificationServiceDecodeError(
            "production network qualification service result is noncanonical"
        )
    return result


def production_network_qualification_service_result_sha256(
    value: ProductionNetworkQualificationServiceResult,
) -> str:
    return hashlib.sha256(
        encode_production_network_qualification_service_result(value)
    ).hexdigest()


def write_production_network_qualification_service_result(
    path: Path,
    value: ProductionNetworkQualificationServiceResult,
) -> None:
    payload = encode_production_network_qualification_service_result(value)
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    except FileExistsError as exc:
        raise ProductionNetworkQualificationServiceAlreadyExistsError(path) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def read_production_network_qualification_service_result(
    path: Path,
) -> ProductionNetworkQualificationServiceResult:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError("unsafe")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 65_536)
            if not chunk:
                break
            chunks.append(chunk)
        payload = b"".join(chunks)
    except OSError as exc:
        raise ProductionNetworkQualificationServiceDecodeError(
            "production network qualification service result is unavailable"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return decode_production_network_qualification_service_result(payload)
