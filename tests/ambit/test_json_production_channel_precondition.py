from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.production_channel_precondition import (
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
    ProductionChannelPreconditionValidationError,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_channel_precondition import (
    ProductionChannelPreconditionAlreadyExistsError,
    ProductionChannelPreconditionDecodeError,
    decode_production_channel_precondition_receipt,
    encode_production_channel_precondition_receipt,
    production_channel_precondition_receipt_sha256,
    read_production_channel_precondition_receipt,
    write_production_channel_precondition_receipt,
)


NOW = datetime(2026, 10, 15, 13, 0, tzinfo=timezone.utc)


def receipt() -> ProductionChannelPreconditionReceipt:
    return ProductionChannelPreconditionReceipt(
        run_id="production-lifecycle-20261015-001",
        created_at_utc=NOW,
        channel=SensorChannel.PROCESS_LIFECYCLE,
        kind=ProductionChannelPreconditionKind.EVENT_STREAM_READY,
        subject_sha256="1" * 64,
        compatibility_epoch_id="compatibility-sha256:" + "2" * 64,
        compatibility_manifest_sha256="3" * 64,
        channel_implementation_sha256="4" * 64,
        channel_configuration_sha256="5" * 64,
        qualification_evidence_sha256="6" * 64,
        verifier_implementation_sha256="7" * 64,
        artifacts=(
            ProductionChannelPreconditionArtifact(
                artifact_id="process-active-context",
                relative_path="process/active-context.json",
                size_bytes=321,
                sha256="8" * 64,
            ),
        ),
    )


def test_precondition_receipt_round_trips_and_hashes_canonically() -> None:
    payload = encode_production_channel_precondition_receipt(receipt())

    assert decode_production_channel_precondition_receipt(payload) == receipt()
    assert payload.endswith(b"\n")
    assert production_channel_precondition_receipt_sha256(receipt()) == (
        hashlib.sha256(payload).hexdigest()
    )


def test_precondition_kind_is_fixed_by_channel() -> None:
    with pytest.raises(
        ProductionChannelPreconditionValidationError,
        match="kind disagrees with channel",
    ):
        replace(
            receipt(),
            kind=ProductionChannelPreconditionKind.SNAPSHOT_OBSERVED,
        )


def test_precondition_artifacts_are_nonempty_unique_and_canonical() -> None:
    artifact = receipt().artifacts[0]
    with pytest.raises(
        ProductionChannelPreconditionValidationError,
        match="artifacts must be non-empty",
    ):
        replace(receipt(), artifacts=())
    with pytest.raises(
        ProductionChannelPreconditionValidationError,
        match="artifact IDs and paths must be unique",
    ):
        replace(receipt(), artifacts=(artifact, artifact))
    with pytest.raises(
        ProductionChannelPreconditionValidationError,
        match="relative_path must be canonical",
    ):
        replace(artifact, relative_path="../escape.json")


def test_precondition_artifact_may_bind_an_intentionally_empty_file() -> None:
    artifact = replace(
        receipt().artifacts[0],
        size_bytes=0,
        sha256=hashlib.sha256(b"").hexdigest(),
    )

    value = replace(receipt(), artifacts=(artifact,))

    assert decode_production_channel_precondition_receipt(
        encode_production_channel_precondition_receipt(value)
    ) == value


def test_precondition_decoder_rejects_noncanonical_or_unknown_fields() -> None:
    payload = encode_production_channel_precondition_receipt(receipt())
    with pytest.raises(ProductionChannelPreconditionDecodeError):
        decode_production_channel_precondition_receipt(
            payload.replace(b'"artifacts"', b'"extra":1,"artifacts"')
        )
    with pytest.raises(ProductionChannelPreconditionDecodeError):
        decode_production_channel_precondition_receipt(payload.replace(b'":', b'": ', 1))


def test_precondition_store_is_write_once(tmp_path) -> None:
    path = tmp_path / "process-lifecycle.json"
    write_production_channel_precondition_receipt(path, receipt())

    assert read_production_channel_precondition_receipt(path) == receipt()
    with pytest.raises(ProductionChannelPreconditionAlreadyExistsError):
        write_production_channel_precondition_receipt(path, receipt())

