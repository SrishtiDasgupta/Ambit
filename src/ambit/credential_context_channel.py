"""Common-channel mapping for privacy-safe credential-context snapshots."""

from __future__ import annotations

import re

from .schemas.credential_context import CredentialContextSnapshot
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelOutcome,
    SensorChannelPlan,
    SensorCollectionMode,
    SensorTerminalDisposition,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
CREDENTIAL_CONTEXT_EVIDENCE_ARTIFACT_IDS_V01 = (
    "credential-context-snapshot",
)
CREDENTIAL_CONTEXT_PRODUCER_V01 = VersionedReference(
    "ambit-credential-context-snapshotter", "0.1"
)
CREDENTIAL_CONTEXT_SCOPE_V01 = VersionedReference(
    "ambit-cgroup-v2-target-and-descendants", "0.1"
)


def credential_context_channel_plan(configuration_sha256: str) -> SensorChannelPlan:
    """Build the fixed v0.1 credential-context channel plan."""

    if (
        not isinstance(configuration_sha256, str)
        or _SHA256.fullmatch(configuration_sha256) is None
    ):
        raise ValueError("configuration_sha256 must be a lowercase SHA-256 digest")
    return SensorChannelPlan(
        channel=SensorChannel.CREDENTIAL_CONTEXT,
        producer=CREDENTIAL_CONTEXT_PRODUCER_V01,
        configuration_sha256=configuration_sha256,
        scope=CREDENTIAL_CONTEXT_SCOPE_V01,
        collection_mode=SensorCollectionMode.SNAPSHOT_SEQUENCE,
        applicability=SensorApplicability.ALWAYS,
        evidence_artifact_ids=CREDENTIAL_CONTEXT_EVIDENCE_ARTIFACT_IDS_V01,
    )


def build_credential_context_channel_outcome(
    snapshot: CredentialContextSnapshot,
) -> SensorChannelOutcome:
    """Map one complete snapshot without manufacturing credential operations."""

    if not isinstance(snapshot, CredentialContextSnapshot):
        raise TypeError("snapshot must be CredentialContextSnapshot")
    observed = len(snapshot.annotations)
    return SensorChannelOutcome(
        channel=SensorChannel.CREDENTIAL_CONTEXT,
        disposition=(
            SensorTerminalDisposition.COLLECTED
            if observed
            else SensorTerminalDisposition.COLLECTED_EMPTY
        ),
        evidence_artifact_ids=CREDENTIAL_CONTEXT_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=observed,
        lost_records=0,
        reason_code=None,
    )
