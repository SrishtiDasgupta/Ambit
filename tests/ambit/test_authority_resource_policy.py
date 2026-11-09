from __future__ import annotations

import pytest

from src.ambit.authority_resource_policy import (
    apply_resource_policy_resolution,
    resolve_filesystem_resource_policy,
    resolve_network_resource_policy,
)
from src.ambit.schemas.authority_resource_policy import (
    AuthorityResourcePolicy,
    AuthorityResourcePolicyValidationError,
    FilesystemPathPolicy,
    NetworkScopePolicy,
    ResourcePolicyDisposition,
    ResourcePolicyResolution,
)
from src.ambit.storage.json_authority_resource_policy import (
    decode_authority_resource_policy,
    decode_resource_policy_resolution,
    encode_authority_resource_policy,
    encode_resource_policy_resolution,
)
from src.ambit.schemas.filesystem_sensor_records import FilesystemAccessMode
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkTransport,
    NetworkResolvedAddress,
)
from src.ambit.schemas.network_operation_records import derive_network_address_identity
from src.ambit.schemas.task_authority import AuthorityBinding, AuthorityBindings
from tests.ambit.test_authority_observation_projection import (
    CONTRACT_TASK_ID,
    TASK_ID,
    bind_filesystem,
    bind_network,
    filesystem_operations,
    network_operations,
)
from src.ambit.authority_observation_projection import (
    project_filesystem_authority_observations,
    project_network_authority_observations,
)


def test_filesystem_policy_matches_typed_path_before_hash_projection() -> None:
    operation = filesystem_operations()[0]
    policy = FilesystemPathPolicy(
        policy_id="lammps-inputs",
        binding_name="task-files",
        logical_identity="authority-file-scope:lammps-inputs",
        path_prefix=b"/scratch",
        include_descendants=True,
        allowed_access_modes=(FilesystemAccessMode.READ,),
    )

    resolution = resolve_filesystem_resource_policy(operation, (policy,))
    raw = project_filesystem_authority_observations(
        operations=(operation,),
        bindings=bind_filesystem((operation,), ()),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )[0]
    projected = apply_resource_policy_resolution(raw, resolution)

    assert resolution.disposition is ResourcePolicyDisposition.MATCHED
    assert projected.resource_canonical_identity == policy.logical_identity
    assert ("resource-policy-id", policy.policy_id) in projected.attributes
    assert projected.source_operation_record_id == raw.source_operation_record_id
    assert projected.record_id != raw.record_id


def test_filesystem_policy_does_not_authorize_sibling_prefix() -> None:
    operation = filesystem_operations()[0]
    policy = FilesystemPathPolicy(
        policy_id="scratch-other",
        binding_name="task-files",
        logical_identity="authority-file-scope:scratch-other",
        path_prefix=b"/scratch-other",
        include_descendants=True,
        allowed_access_modes=(FilesystemAccessMode.READ,),
    )

    resolution = resolve_filesystem_resource_policy(operation, (policy,))

    assert resolution.disposition is ResourcePolicyDisposition.OUTSIDE_POLICY
    assert resolution.logical_identity is None


def test_network_policy_matches_cidr_transport_and_port() -> None:
    operation = network_operations()[0]
    policy = NetworkScopePolicy(
        policy_id="mpi-fabric",
        binding_name="mpi-network-resources",
        logical_identity="authority-network-scope:run-mpi",
        address_families=(NetworkAddressFamily.IPV4,),
        transports=(NetworkTransport.TCP,),
        peer_cidrs=("192.0.2.0/24",),
        port_ranges=((1, 65535),),
        dns_names=(),
        peer_address_binding_name=None,
    )

    resolution = resolve_network_resource_policy(operation, (policy,))
    raw = project_network_authority_observations(
        operations=(operation,),
        bindings=bind_network((operation,)),
        contract_task_id=CONTRACT_TASK_ID,
        task_vertex_id=TASK_ID,
    )[0]
    projected = apply_resource_policy_resolution(raw, resolution)

    assert resolution.disposition is ResourcePolicyDisposition.MATCHED
    assert projected.resource_canonical_identity == policy.logical_identity


def test_network_policy_refuses_external_peer() -> None:
    operation = network_operations()[0]
    policy = NetworkScopePolicy(
        policy_id="mpi-fabric",
        binding_name="mpi-network-resources",
        logical_identity="authority-network-scope:run-mpi",
        address_families=(NetworkAddressFamily.IPV4,),
        transports=(NetworkTransport.TCP,),
        peer_cidrs=("198.51.100.0/24",),
        port_ranges=((1, 65535),),
        dns_names=(),
        peer_address_binding_name=None,
    )

    resolution = resolve_network_resource_policy(operation, (policy,))

    assert resolution.disposition is ResourcePolicyDisposition.OUTSIDE_POLICY
    assert resolution.logical_identity is None


def test_network_policy_can_require_scheduler_allocated_peer() -> None:
    operation = network_operations()[0]
    policy = NetworkScopePolicy(
        policy_id="allocated-mpi-fabric",
        binding_name="mpi-network-resources",
        logical_identity="authority-network-scope:allocated-mpi",
        address_families=(NetworkAddressFamily.IPV4,),
        transports=(NetworkTransport.TCP,),
        peer_cidrs=(),
        port_ranges=((1, 65535),),
        dns_names=(),
        peer_address_binding_name="allocated-node-addresses",
    )
    allocated = AuthorityBindings(
        run_id=operation.envelope.run_id,
        values=(
            AuthorityBinding(
                binding_name="allocated-node-addresses",
                canonical_identities=(
                    derive_network_address_identity(
                        NetworkResolvedAddress(
                            NetworkAddressFamily.IPV4, b"192.0.2.10"
                        )
                    ),
                ),
            ),
        ),
    )

    matched = resolve_network_resource_policy(
        operation, (policy,), dynamic_bindings=allocated
    )
    unresolved = resolve_network_resource_policy(operation, (policy,))

    assert matched.disposition is ResourcePolicyDisposition.MATCHED
    assert unresolved.disposition is ResourcePolicyDisposition.UNRESOLVED_EVIDENCE


def test_resource_policy_has_canonical_round_trip() -> None:
    value = AuthorityResourcePolicy(
        policy_id="scientific-task-policy",
        task_id="task:scientific:v1",
        contract_sha256="a" * 64,
        filesystem_policies=(
            FilesystemPathPolicy(
                policy_id="task-files",
                binding_name="task-files",
                logical_identity="authority-file-scope:task-files",
                path_prefix=b"/scratch/run",
                include_descendants=True,
                allowed_access_modes=(FilesystemAccessMode.READ,),
            ),
        ),
        network_policies=(
            NetworkScopePolicy(
                policy_id="mpi-fabric",
                binding_name="mpi-network-resources",
                logical_identity="authority-network-scope:mpi-fabric",
                address_families=(NetworkAddressFamily.IPV4,),
                transports=(NetworkTransport.TCP,),
                peer_cidrs=("192.0.2.0/24",),
                port_ranges=((1, 65535),),
                dns_names=(),
                peer_address_binding_name=None,
            ),
        ),
    )

    assert decode_authority_resource_policy(
        encode_authority_resource_policy(value)
    ) == value


def test_empty_resource_policy_is_valid_for_non_resource_bindings() -> None:
    value = AuthorityResourcePolicy(
        policy_id="scheduler-only-policy",
        task_id="task:scheduler-only:v1",
        contract_sha256="a" * 64,
        filesystem_policies=(),
        network_policies=(),
    )

    assert decode_authority_resource_policy(
        encode_authority_resource_policy(value)
    ) == value


def test_resource_policy_resolution_has_canonical_round_trip() -> None:
    resolution = ResourcePolicyResolution(
        source_operation_record_id="record-sha256:" + "a" * 64,
        disposition=ResourcePolicyDisposition.MATCHED,
        binding_name="task-files",
        policy_id="repository",
        logical_identity="authority-file-scope:repository",
        reason_code=None,
    )

    payload = encode_resource_policy_resolution(resolution)

    assert decode_resource_policy_resolution(payload) == resolution
    with pytest.raises(
        AuthorityResourcePolicyValidationError,
        match="resource policy resolution is noncanonical",
    ):
        decode_resource_policy_resolution(payload.rstrip() + b" \n")
