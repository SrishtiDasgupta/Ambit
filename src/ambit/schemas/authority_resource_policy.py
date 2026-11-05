"""Typed workload-neutral filesystem and network authority policies."""

from __future__ import annotations

import enum
import ipaddress
import posixpath
import re
from dataclasses import dataclass

from .filesystem_sensor_records import FilesystemAccessMode
from .network_sensor_records import NetworkAddressFamily, NetworkTransport


AUTHORITY_RESOURCE_POLICY_SCHEMA_V01 = "ambit.authority-resource-policy/v0.1"
RESOURCE_POLICY_RESOLUTION_SCHEMA_V01 = "ambit.resource-policy-resolution/v0.1"
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")


class AuthorityResourcePolicyValidationError(ValueError):
    """Raised when a resource policy is ambiguous or unsafe."""


class ResourcePolicyDisposition(str, enum.Enum):
    MATCHED = "matched"
    OUTSIDE_POLICY = "outside-policy"
    UNRESOLVED_EVIDENCE = "unresolved-evidence"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class AuthorityResourcePolicy:
    policy_id: str
    task_id: str
    contract_sha256: str
    filesystem_policies: tuple[FilesystemPathPolicy, ...]
    network_policies: tuple[NetworkScopePolicy, ...]
    schema_version: str = AUTHORITY_RESOURCE_POLICY_SCHEMA_V01

    def __post_init__(self) -> None:
        _token(self.policy_id, "policy_id")
        _text(self.task_id, "task_id")
        if not isinstance(self.contract_sha256, str) or _SHA.fullmatch(
            self.contract_sha256
        ) is None:
            raise AuthorityResourcePolicyValidationError(
                "contract_sha256 is invalid"
            )
        for values, expected, field in (
            (self.filesystem_policies, FilesystemPathPolicy, "filesystem policies"),
            (self.network_policies, NetworkScopePolicy, "network policies"),
        ):
            if (
                not isinstance(values, tuple)
                or any(not isinstance(item, expected) for item in values)
                or tuple(item.policy_id for item in values)
                != tuple(sorted({item.policy_id for item in values}))
            ):
                raise AuthorityResourcePolicyValidationError(
                    f"{field} must be unique and ordered"
                )
        policy_ids = tuple(
            item.policy_id
            for item in (*self.filesystem_policies, *self.network_policies)
        )
        if len(policy_ids) != len(set(policy_ids)):
            raise AuthorityResourcePolicyValidationError(
                "resource policy IDs must be globally unique"
            )
        if self.schema_version != AUTHORITY_RESOURCE_POLICY_SCHEMA_V01:
            raise AuthorityResourcePolicyValidationError(
                "unsupported resource policy schema"
            )


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise AuthorityResourcePolicyValidationError(f"{field} is invalid")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AuthorityResourcePolicyValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class FilesystemPathPolicy:
    policy_id: str
    binding_name: str
    logical_identity: str
    path_prefix: bytes
    include_descendants: bool
    allowed_access_modes: tuple[FilesystemAccessMode, ...]

    def __post_init__(self) -> None:
        _token(self.policy_id, "policy_id")
        _token(self.binding_name, "binding_name")
        _text(self.logical_identity, "logical_identity")
        if (
            not isinstance(self.path_prefix, bytes)
            or not self.path_prefix.startswith(b"/")
            or b"\0" in self.path_prefix
            or posixpath.normpath(self.path_prefix) != self.path_prefix
        ):
            raise AuthorityResourcePolicyValidationError(
                "path prefix must be a normalized absolute byte path"
            )
        if not isinstance(self.include_descendants, bool):
            raise AuthorityResourcePolicyValidationError(
                "include_descendants must be boolean"
            )
        if (
            not isinstance(self.allowed_access_modes, tuple)
            or not self.allowed_access_modes
            or any(
                not isinstance(item, FilesystemAccessMode)
                for item in self.allowed_access_modes
            )
            or self.allowed_access_modes
            != tuple(
                sorted(set(self.allowed_access_modes), key=lambda item: item.value)
            )
        ):
            raise AuthorityResourcePolicyValidationError(
                "allowed access modes must be unique and ordered"
            )


@dataclass(frozen=True)
class NetworkScopePolicy:
    policy_id: str
    binding_name: str
    logical_identity: str
    address_families: tuple[NetworkAddressFamily, ...]
    transports: tuple[NetworkTransport, ...]
    peer_cidrs: tuple[str, ...]
    port_ranges: tuple[tuple[int, int], ...]
    dns_names: tuple[bytes, ...]
    peer_address_binding_name: str | None

    def __post_init__(self) -> None:
        _token(self.policy_id, "policy_id")
        _token(self.binding_name, "binding_name")
        _text(self.logical_identity, "logical_identity")
        if self.peer_address_binding_name is not None:
            _token(self.peer_address_binding_name, "peer_address_binding_name")
        if (
            not isinstance(self.address_families, tuple)
            or any(
                not isinstance(item, NetworkAddressFamily)
                for item in self.address_families
            )
            or self.address_families
            != tuple(sorted(set(self.address_families), key=lambda item: item.value))
        ):
            raise AuthorityResourcePolicyValidationError(
                "network address families are invalid"
            )
        if (
            not isinstance(self.transports, tuple)
            or any(not isinstance(item, NetworkTransport) for item in self.transports)
            or self.transports
            != tuple(sorted(set(self.transports), key=lambda item: item.value))
        ):
            raise AuthorityResourcePolicyValidationError(
                "network transports are invalid"
            )
        try:
            canonical_cidrs = tuple(
                str(ipaddress.ip_network(item, strict=True)) for item in self.peer_cidrs
            )
        except (TypeError, ValueError) as exc:
            raise AuthorityResourcePolicyValidationError(
                "peer CIDRs are invalid"
            ) from exc
        if self.peer_cidrs != tuple(sorted(set(canonical_cidrs))):
            raise AuthorityResourcePolicyValidationError(
                "peer CIDRs must be canonical, unique, and ordered"
            )
        if (
            not isinstance(self.port_ranges, tuple)
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or any(
                    isinstance(value, bool) or not isinstance(value, int)
                    for value in item
                )
                or item[0] < 0
                or item[1] > 65535
                or item[0] > item[1]
                for item in self.port_ranges
            )
            or self.port_ranges != tuple(sorted(set(self.port_ranges)))
            or any(
                left[1] >= right[0]
                for left, right in zip(self.port_ranges, self.port_ranges[1:])
            )
        ):
            raise AuthorityResourcePolicyValidationError("port ranges are invalid")
        if (
            not isinstance(self.dns_names, tuple)
            or self.dns_names != tuple(sorted(set(self.dns_names)))
            or any(
                not isinstance(item, bytes)
                or not item
                or len(item) > 253
                or b"\0" in item
                for item in self.dns_names
            )
        ):
            raise AuthorityResourcePolicyValidationError("DNS names are invalid")
        if (
            not self.peer_cidrs
            and not self.dns_names
            and self.peer_address_binding_name is None
        ):
            raise AuthorityResourcePolicyValidationError(
                "network policy requires peers or DNS names"
            )
        if (
            (self.peer_cidrs or self.peer_address_binding_name is not None)
            and (
                not self.address_families
                or not self.transports
                or not self.port_ranges
            )
        ):
            raise AuthorityResourcePolicyValidationError(
                "IP network policy requires family, transport, and port ranges"
            )
        if not self.peer_cidrs and self.peer_address_binding_name is None and (
            self.address_families or self.transports or self.port_ranges
        ):
            raise AuthorityResourcePolicyValidationError(
                "DNS-only policy forbids unused IP selectors"
            )


@dataclass(frozen=True)
class ResourcePolicyResolution:
    source_operation_record_id: str
    disposition: ResourcePolicyDisposition
    binding_name: str | None
    policy_id: str | None
    logical_identity: str | None
    reason_code: str | None
    schema_version: str = RESOURCE_POLICY_RESOLUTION_SCHEMA_V01

    def __post_init__(self) -> None:
        if (
            not isinstance(self.source_operation_record_id, str)
            or _RECORD_ID.fullmatch(self.source_operation_record_id) is None
        ):
            raise AuthorityResourcePolicyValidationError(
                "source operation identity is invalid"
            )
        if not isinstance(self.disposition, ResourcePolicyDisposition):
            raise AuthorityResourcePolicyValidationError("disposition is invalid")
        matched = self.disposition is ResourcePolicyDisposition.MATCHED
        values = (self.binding_name, self.policy_id, self.logical_identity)
        if matched:
            if any(item is None for item in values) or self.reason_code is not None:
                raise AuthorityResourcePolicyValidationError(
                    "matched resolution is incomplete"
                )
            _token(self.binding_name, "binding_name")
            _token(self.policy_id, "policy_id")
            _text(self.logical_identity, "logical_identity")
        elif any(item is not None for item in values) or not self.reason_code:
            raise AuthorityResourcePolicyValidationError(
                "unmatched resolution is invalid"
            )
        if self.schema_version != RESOURCE_POLICY_RESOLUTION_SCHEMA_V01:
            raise AuthorityResourcePolicyValidationError(
                "unsupported policy resolution schema"
            )
