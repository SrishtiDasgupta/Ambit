from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationCell,
    NetworkQualificationEvidenceSource,
    NetworkQualificationNamespace,
    NetworkQualificationProfile,
    NetworkQualificationValidationError,
    build_network_qualification_matrix,
)
from src.ambit.schemas.network_sensor_records import NetworkSensorScopeMatch


def test_frozen_matrix_covers_every_required_behavior_without_selective_omission() -> None:
    matrix = build_network_qualification_matrix()

    assert len(matrix) == 92
    assert {item.profile for item in matrix} == set(NetworkQualificationProfile)
    exceptional = {
        NetworkQualificationProfile.LOSS_SENTINEL,
        NetworkQualificationProfile.INTERRUPTED_INFLIGHT,
    }
    assert all(
        sum(item.profile is profile for item in matrix) == (1 if profile in exceptional else 3)
        for profile in NetworkQualificationProfile
    )
    assert tuple(item.cell_id for item in matrix) == tuple(
        f"{item.profile.value}-r{item.repeat}" for item in matrix
    )


def test_dns_scope_namespace_and_loss_cells_freeze_distinct_evidence_requirements() -> None:
    indexed = {item.profile: item for item in build_network_qualification_matrix()}

    for profile in (
        NetworkQualificationProfile.DNS_SUCCESS,
        NetworkQualificationProfile.DNS_NO_ANSWER,
        NetworkQualificationProfile.DNS_FAILURE,
    ):
        assert indexed[profile].evidence_source is NetworkQualificationEvidenceSource.TRUSTED_DNS

    assert (
        indexed[NetworkQualificationProfile.DESCENDANT_SCOPE].scope_match
        is NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    assert (
        indexed[NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE].namespace
        is NetworkQualificationNamespace.APPTAINER_ISOLATED
    )
    loss = indexed[NetworkQualificationProfile.LOSS_SENTINEL]
    assert loss.expected_attempts == 16_384
    assert loss.ring_capacity_bytes == 4_096
    assert loss.drain_interval_microseconds == 1_000_000


def test_cell_rejects_configuration_that_weakens_profile_semantics() -> None:
    matrix = build_network_qualification_matrix()
    dns = next(item for item in matrix if item.profile is NetworkQualificationProfile.DNS_SUCCESS)
    descendant = next(
        item for item in matrix if item.profile is NetworkQualificationProfile.DESCENDANT_SCOPE
    )
    namespace = next(
        item
        for item in matrix
        if item.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
    )
    loss = next(item for item in matrix if item.profile is NetworkQualificationProfile.LOSS_SENTINEL)

    with pytest.raises(NetworkQualificationValidationError, match="DNS"):
        replace(dns, evidence_source=NetworkQualificationEvidenceSource.KERNEL_SOCKET)
    with pytest.raises(NetworkQualificationValidationError, match="descendant"):
        replace(descendant, scope_match=NetworkSensorScopeMatch.EXACT)
    with pytest.raises(NetworkQualificationValidationError, match="Apptainer"):
        replace(namespace, namespace=NetworkQualificationNamespace.HOST)
    with pytest.raises(NetworkQualificationValidationError, match="loss-sentinel"):
        replace(loss, ring_capacity_bytes=262_144)


def test_matrix_repeat_count_is_validated_but_cannot_change_the_frozen_default() -> None:
    assert len(build_network_qualification_matrix(normal_repeats=1)) == 32
    with pytest.raises(NetworkQualificationValidationError, match="positive"):
        build_network_qualification_matrix(normal_repeats=0)
