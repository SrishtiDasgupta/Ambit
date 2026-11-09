"""Canonical JSON codec for frozen authority resource policies."""

from __future__ import annotations

import base64
import json

from ..schemas.authority_resource_policy import (
    AuthorityResourcePolicy,
    AuthorityResourcePolicyValidationError,
    FilesystemPathPolicy,
    NetworkScopePolicy,
    ResourcePolicyDisposition,
    ResourcePolicyResolution,
)
from ..schemas.filesystem_sensor_records import FilesystemAccessMode
from ..schemas.network_sensor_records import NetworkAddressFamily, NetworkTransport


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _binary(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def _decode_binary(value: object) -> bytes:
    if not isinstance(value, str):
        raise AuthorityResourcePolicyValidationError("binary field is invalid")
    try:
        decoded = base64.b64decode(value, validate=True)
    except ValueError as exc:
        raise AuthorityResourcePolicyValidationError("binary field is invalid") from exc
    if _binary(decoded) != value:
        raise AuthorityResourcePolicyValidationError("binary field is noncanonical")
    return decoded


def _exact(value: object, fields: set[str], context: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise AuthorityResourcePolicyValidationError(f"{context} fields are invalid")
    return value


def encode_authority_resource_policy(value: AuthorityResourcePolicy) -> bytes:
    if not isinstance(value, AuthorityResourcePolicy):
        raise TypeError("value must be an AuthorityResourcePolicy")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "policy_id": value.policy_id,
            "task_id": value.task_id,
            "contract_sha256": value.contract_sha256,
            "filesystem_policies": [
                {
                    "policy_id": item.policy_id,
                    "binding_name": item.binding_name,
                    "logical_identity": item.logical_identity,
                    "path_prefix_base64": _binary(item.path_prefix),
                    "include_descendants": item.include_descendants,
                    "allowed_access_modes": [
                        mode.value for mode in item.allowed_access_modes
                    ],
                }
                for item in value.filesystem_policies
            ],
            "network_policies": [
                {
                    "policy_id": item.policy_id,
                    "binding_name": item.binding_name,
                    "logical_identity": item.logical_identity,
                    "address_families": [
                        family.value for family in item.address_families
                    ],
                    "transports": [transport.value for transport in item.transports],
                    "peer_cidrs": list(item.peer_cidrs),
                    "port_ranges": [list(pair) for pair in item.port_ranges],
                    "dns_names_base64": [_binary(name) for name in item.dns_names],
                    "peer_address_binding_name": item.peer_address_binding_name,
                }
                for item in value.network_policies
            ],
        }
    )


def decode_authority_resource_policy(payload: bytes) -> AuthorityResourcePolicy:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "policy_id",
                "task_id",
                "contract_sha256",
                "filesystem_policies",
                "network_policies",
            },
            "resource policy",
        )
        filesystem = data["filesystem_policies"]
        network = data["network_policies"]
        if not isinstance(filesystem, list) or not isinstance(network, list):
            raise AuthorityResourcePolicyValidationError("policy arrays are invalid")
        filesystem_fields = {
            "policy_id",
            "binding_name",
            "logical_identity",
            "path_prefix_base64",
            "include_descendants",
            "allowed_access_modes",
        }
        network_fields = {
            "policy_id",
            "binding_name",
            "logical_identity",
            "address_families",
            "transports",
            "peer_cidrs",
            "port_ranges",
            "dns_names_base64",
            "peer_address_binding_name",
        }
        result = AuthorityResourcePolicy(
            policy_id=data["policy_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            contract_sha256=data["contract_sha256"],  # type: ignore[arg-type]
            filesystem_policies=tuple(
                FilesystemPathPolicy(
                    policy_id=item["policy_id"],
                    binding_name=item["binding_name"],
                    logical_identity=item["logical_identity"],
                    path_prefix=_decode_binary(item["path_prefix_base64"]),
                    include_descendants=item["include_descendants"],
                    allowed_access_modes=tuple(
                        FilesystemAccessMode(mode)
                        for mode in item["allowed_access_modes"]
                    ),
                )
                for raw in filesystem
                for item in [_exact(raw, filesystem_fields, "filesystem policy")]
            ),
            network_policies=tuple(
                NetworkScopePolicy(
                    policy_id=item["policy_id"],
                    binding_name=item["binding_name"],
                    logical_identity=item["logical_identity"],
                    address_families=tuple(
                        NetworkAddressFamily(family)
                        for family in item["address_families"]
                    ),
                    transports=tuple(
                        NetworkTransport(transport)
                        for transport in item["transports"]
                    ),
                    peer_cidrs=tuple(item["peer_cidrs"]),
                    port_ranges=tuple(tuple(pair) for pair in item["port_ranges"]),
                    dns_names=tuple(
                        _decode_binary(name) for name in item["dns_names_base64"]
                    ),
                    peer_address_binding_name=item["peer_address_binding_name"],
                )
                for raw in network
                for item in [_exact(raw, network_fields, "network policy")]
            ),
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise AuthorityResourcePolicyValidationError(
            "authority resource policy is invalid"
        ) from exc
    if encode_authority_resource_policy(result) != payload:
        raise AuthorityResourcePolicyValidationError(
            "authority resource policy is noncanonical"
        )
    return result


def encode_resource_policy_resolution(value: ResourcePolicyResolution) -> bytes:
    """Encode one independently replayable policy decision as canonical JSONL."""

    if not isinstance(value, ResourcePolicyResolution):
        raise TypeError("value must be a ResourcePolicyResolution")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "source_operation_record_id": value.source_operation_record_id,
            "disposition": value.disposition.value,
            "binding_name": value.binding_name,
            "policy_id": value.policy_id,
            "logical_identity": value.logical_identity,
            "reason_code": value.reason_code,
        }
    )


def decode_resource_policy_resolution(payload: bytes) -> ResourcePolicyResolution:
    """Decode one canonical policy decision without accepting extra fields."""

    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "source_operation_record_id",
                "disposition",
                "binding_name",
                "policy_id",
                "logical_identity",
                "reason_code",
            },
            "resource policy resolution",
        )
        result = ResourcePolicyResolution(
            source_operation_record_id=data["source_operation_record_id"],  # type: ignore[arg-type]
            disposition=ResourcePolicyDisposition(data["disposition"]),
            binding_name=data["binding_name"],  # type: ignore[arg-type]
            policy_id=data["policy_id"],  # type: ignore[arg-type]
            logical_identity=data["logical_identity"],  # type: ignore[arg-type]
            reason_code=data["reason_code"],  # type: ignore[arg-type]
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise AuthorityResourcePolicyValidationError(
            "resource policy resolution is invalid"
        ) from exc
    if encode_resource_policy_resolution(result) != payload:
        raise AuthorityResourcePolicyValidationError(
            "resource policy resolution is noncanonical"
        )
    return result
