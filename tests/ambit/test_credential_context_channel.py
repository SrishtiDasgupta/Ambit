from __future__ import annotations

from datetime import datetime, timezone

from src.ambit.credential_context_channel import (
    CREDENTIAL_CONTEXT_EVIDENCE_ARTIFACT_IDS_V01,
    build_credential_context_channel_outcome,
    credential_context_channel_plan,
)
from src.ambit.schemas.credential_context import CredentialContextSnapshot
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorCollectionMode,
    SensorTerminalDisposition,
)


def _empty_snapshot() -> CredentialContextSnapshot:
    return CredentialContextSnapshot(
        run_id="production-run-001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        snapshot_sequence=1,
        captured_at_utc=datetime(2026, 10, 14, 12, 30, tzinfo=timezone.utc),
        target_cgroup_id=771,
        classification_manifest_sha256="a" * 64,
        source_process_stream_sha256="b" * 64,
        annotations=(),
    )


def test_credential_channel_plan_is_always_applicable_snapshot_sequence() -> None:
    plan = credential_context_channel_plan("c" * 64)

    assert plan.channel is SensorChannel.CREDENTIAL_CONTEXT
    assert plan.collection_mode is SensorCollectionMode.SNAPSHOT_SEQUENCE
    assert plan.applicability is SensorApplicability.ALWAYS
    assert plan.evidence_artifact_ids == CREDENTIAL_CONTEXT_EVIDENCE_ARTIFACT_IDS_V01


def test_complete_empty_snapshot_is_collected_empty_not_unavailable() -> None:
    outcome = build_credential_context_channel_outcome(_empty_snapshot())

    assert outcome.channel is SensorChannel.CREDENTIAL_CONTEXT
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED_EMPTY
    assert outcome.observed_records == 0
    assert outcome.lost_records == 0
    assert outcome.reason_code is None
