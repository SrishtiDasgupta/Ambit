"""Resolve typed operations against frozen workload-neutral resource policy."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import posixpath

from .schemas.authority_resource_policy import (
    FilesystemPathPolicy,
    NetworkScopePolicy,
    ResourcePolicyDisposition,
    ResourcePolicyResolution,
)
from .schemas.filesystem_operation_records import FilesystemOpenOperationRecord
from .schemas.filesystem_sensor_records import FilesystemPathResolution
from .schemas.network_operation_records import (
    NetworkCanonicalOperationRecord,
    NetworkNameResolutionOperationRecord,
    NetworkSocketOperationRecord,
    derive_network_address_identity,
)
from .schemas.network_sensor_records import NetworkAddressFamily, NetworkResolvedAddress
from .schemas.task_authority import AuthorityBindings, AuthorityObservation


class AuthorityResourcePolicyError(ValueError):
    """Raised when a typed operation cannot be classified deterministically."""


def _resolution(
    source_id: str,
    matches: tuple[object, ...],
    *,
    unresolved_reason: str | None = None,
) -> ResourcePolicyResolution:
    if unresolved_reason is not None:
        return ResourcePolicyResolution(
            source_operation_record_id=source_id,
            disposition=ResourcePolicyDisposition.UNRESOLVED_EVIDENCE,
            binding_name=None,
            policy_id=None,
            logical_identity=None,
            reason_code=unresolved_reason,
        )
    if not matches:
        return ResourcePolicyResolution(
            source_operation_record_id=source_id,
            disposition=ResourcePolicyDisposition.OUTSIDE_POLICY,
            binding_name=None,
            policy_id=None,
            logical_identity=None,
            reason_code="no-resource-policy-matched",
        )
    if len(matches) != 1:
        return ResourcePolicyResolution(
            source_operation_record_id=source_id,
            disposition=ResourcePolicyDisposition.AMBIGUOUS,
            binding_name=None,
            policy_id=None,
            logical_identity=None,
            reason_code="multiple-resource-policies-matched",
        )
    policy = matches[0]
    return ResourcePolicyResolution(
        source_operation_record_id=source_id,
        disposition=ResourcePolicyDisposition.MATCHED,
        binding_name=policy.binding_name,  # type: ignore[attr-defined]
        policy_id=policy.policy_id,  # type: ignore[attr-defined]
        logical_identity=policy.logical_identity,  # type: ignore[attr-defined]
        reason_code=None,
    )


def resolve_filesystem_resource_policy(
    operation: FilesystemOpenOperationRecord,
    policies: tuple[FilesystemPathPolicy, ...],
) -> ResourcePolicyResolution:
    """Match an open operation while its exact path semantics remain available."""

    if not isinstance(operation, FilesystemOpenOperationRecord) or any(
        not isinstance(item, FilesystemPathPolicy) for item in policies
    ):
        raise AuthorityResourcePolicyError("filesystem policy input is invalid")
    observed = operation.resource.reference.path
    if (
        observed.resolution
        not in {
            FilesystemPathResolution.KERNEL_ABSOLUTE,
            FilesystemPathResolution.USER_ABSOLUTE,
        }
        or observed.path is None
        or observed.truncated
        or posixpath.normpath(observed.path) != observed.path
    ):
        return _resolution(
            operation.envelope.record_id,
            (),
            unresolved_reason="filesystem-path-is-not-exact-absolute",
        )
    access = set(operation.access_modes)
    matches = []
    for policy in policies:
        prefix = policy.path_prefix
        path_matches = observed.path == prefix or (
            policy.include_descendants
            and (prefix == b"/" or observed.path.startswith(prefix + b"/"))
        )
        if path_matches and access.issubset(set(policy.allowed_access_modes)):
            matches.append(policy)
    return _resolution(operation.envelope.record_id, tuple(matches))


def _endpoint_matches(
    policy: NetworkScopePolicy,
    operation: NetworkSocketOperationRecord,
    binding_values: dict[str, tuple[str, ...]],
) -> bool:
    endpoint_resource = operation.remote_endpoint or operation.local_endpoint
    if endpoint_resource is None:
        return False
    endpoint = endpoint_resource.endpoint
    if (
        endpoint.truncated
        or endpoint.family not in policy.address_families
        or endpoint.transport not in policy.transports
        or endpoint.family not in {NetworkAddressFamily.IPV4, NetworkAddressFamily.IPV6}
        or endpoint.port is None
    ):
        return False
    try:
        address = ipaddress.ip_address(endpoint.address.decode("ascii"))
    except (UnicodeError, ValueError):
        return False
    cidr_match = any(
        address in ipaddress.ip_network(network, strict=True)
        for network in policy.peer_cidrs
    )
    binding_match = False
    if policy.peer_address_binding_name is not None:
        admitted = binding_values.get(policy.peer_address_binding_name, ())
        address_identity = derive_network_address_identity(
            NetworkResolvedAddress(endpoint.family, endpoint.address)
        )
        binding_match = address_identity in admitted
    return (cidr_match or binding_match) and any(
        start <= endpoint.port <= end for start, end in policy.port_ranges
    )


def resolve_network_resource_policy(
    operation: NetworkCanonicalOperationRecord,
    policies: tuple[NetworkScopePolicy, ...],
    *,
    dynamic_bindings: AuthorityBindings | None = None,
) -> ResourcePolicyResolution:
    """Match DNS or endpoint operations against an independently frozen scope."""

    if not isinstance(
        operation, (NetworkSocketOperationRecord, NetworkNameResolutionOperationRecord)
    ) or any(not isinstance(item, NetworkScopePolicy) for item in policies) or (
        dynamic_bindings is not None
        and not isinstance(dynamic_bindings, AuthorityBindings)
    ):
        raise AuthorityResourcePolicyError("network policy input is invalid")
    binding_values = (
        {}
        if dynamic_bindings is None
        else {
            item.binding_name: item.canonical_identities
            for item in dynamic_bindings.values
        }
    )
    if isinstance(operation, NetworkNameResolutionOperationRecord):
        matches = tuple(
            policy for policy in policies if operation.query.name in policy.dns_names
        )
    else:
        missing_dependencies = tuple(
            policy.peer_address_binding_name
            for policy in policies
            if policy.peer_address_binding_name is not None
            and policy.peer_address_binding_name not in binding_values
        )
        matches = tuple(
            policy
            for policy in policies
            if _endpoint_matches(policy, operation, binding_values)
        )
        if operation.remote_endpoint is None and operation.local_endpoint is None:
            return _resolution(
                operation.envelope.record_id,
                (),
                unresolved_reason="network-endpoint-is-absent",
            )
        if not matches and missing_dependencies:
            return _resolution(
                operation.envelope.record_id,
                (),
                unresolved_reason="network-peer-binding-is-unavailable",
            )
    return _resolution(operation.envelope.record_id, matches)


def _record_id(value: dict[str, object]) -> str:
    payload = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"record-sha256:{hashlib.sha256(payload).hexdigest()}"


def apply_resource_policy_resolution(
    observation: AuthorityObservation,
    resolution: ResourcePolicyResolution,
) -> AuthorityObservation:
    """Create a new derived observation; never mutate the source observation."""

    if (
        not isinstance(observation, AuthorityObservation)
        or not isinstance(resolution, ResourcePolicyResolution)
        or observation.source_operation_record_id
        != resolution.source_operation_record_id
    ):
        raise AuthorityResourcePolicyError(
            "observation and policy resolution disagree"
        )
    attributes = set(observation.attributes)
    attributes.add(("resource-policy-disposition", resolution.disposition.value))
    resource_identity = observation.resource_canonical_identity
    if resolution.disposition is ResourcePolicyDisposition.MATCHED:
        assert resolution.policy_id is not None
        assert resolution.binding_name is not None
        assert resolution.logical_identity is not None
        attributes.update(
            {
                ("resource-policy-id", resolution.policy_id),
                ("resource-policy-binding", resolution.binding_name),
            }
        )
        resource_identity = resolution.logical_identity
    else:
        assert resolution.reason_code is not None
        attributes.add(("resource-policy-reason", resolution.reason_code))
    ordered_attributes = tuple(sorted(attributes))
    material: dict[str, object] = {
        "source_operation_record_id": observation.source_operation_record_id,
        "run_id": observation.run_id,
        "task_id": observation.task_id,
        "source_host": observation.source_host,
        "clock_domain_id": observation.clock_domain_id,
        "observed_monotonic_time_ns": observation.observed_monotonic_time_ns,
        "operation": observation.operation,
        "resource_type": observation.resource_type,
        "initiator_canonical_identity": observation.initiator_canonical_identity,
        "resource_canonical_identity": resource_identity,
        "attributes": [list(item) for item in ordered_attributes],
        "attempted": observation.attempted,
        "succeeded": observation.succeeded,
    }
    return AuthorityObservation(
        record_id=_record_id(material),
        source_operation_record_id=observation.source_operation_record_id,
        run_id=observation.run_id,
        task_id=observation.task_id,
        source_host=observation.source_host,
        clock_domain_id=observation.clock_domain_id,
        observed_monotonic_time_ns=observation.observed_monotonic_time_ns,
        operation=observation.operation,
        resource_type=observation.resource_type,
        initiator_canonical_identity=observation.initiator_canonical_identity,
        resource_canonical_identity=resource_identity,
        attributes=ordered_attributes,
        attempted=observation.attempted,
        succeeded=observation.succeeded,
    )
