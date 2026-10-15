"""Terminal truth from the bounded production network qualification service."""

from __future__ import annotations

import re
from dataclasses import dataclass


PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01 = (
    "ambit.production-network-qualification-service/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_LOOPBACK_V4 = "127.0.0.1"


class ProductionNetworkQualificationServiceError(RuntimeError):
    """Base error for the bounded qualification service contract."""


class ProductionNetworkQualificationServiceValidationError(
    ProductionNetworkQualificationServiceError,
    ValueError,
):
    """Raised when qualification-service terminal truth is inconsistent."""


@dataclass(frozen=True)
class ProductionNetworkQualificationServiceResult:
    """Exact terminal observation from one qualification-only service."""

    bind_address: str
    dns_server_port: int
    tcp_server_port: int
    dns_requests: int
    tcp_connections: int
    dns_query_sha256: str
    dns_response_sha256: str
    schema_version: str = PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NETWORK_QUALIFICATION_SERVICE_SCHEMA_V01:
            raise ProductionNetworkQualificationServiceValidationError(
                "unsupported qualification service schema"
            )
        if self.bind_address != _LOOPBACK_V4:
            raise ProductionNetworkQualificationServiceValidationError(
                "qualification service bind address is invalid"
            )
        for value in (self.dns_server_port, self.tcp_server_port):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 65_535
            ):
                raise ProductionNetworkQualificationServiceValidationError(
                    "qualification service port is invalid"
                )
        for value in (self.dns_requests, self.tcp_connections):
            if isinstance(value, bool) or not isinstance(value, int) or value != 1:
                raise ProductionNetworkQualificationServiceValidationError(
                    "qualification service terminal counts are invalid"
                )
        for value in (self.dns_query_sha256, self.dns_response_sha256):
            if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
                raise ProductionNetworkQualificationServiceValidationError(
                    "qualification service digest is invalid"
                )
