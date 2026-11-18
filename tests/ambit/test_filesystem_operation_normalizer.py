from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_normalizer import (
    FilesystemOperationNormalizationError,
    normalize_filesystem_open_operations,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemObjectReference,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
    FilesystemSensorStatus,
)
from src.ambit.storage.jsonl_filesystem_operations import (
    FilesystemOperationDecodeError,
    decode_filesystem_operation_record,
    encode_filesystem_operation_record,
    read_filesystem_operation_stream,
    write_filesystem_operation_stream,
)
from tests.ambit.test_filesystem_sensor_records import (
    context,
    health,
    open_event,
)


RUN_ID = "ambit-identity-pilot-test-001"
ARTIFACT = "filesystem-terminal/filesystem.jsonl"


def stream(event=None):
    return (
        context(),
        health(FilesystemSensorStatus.STARTED),
        event or open_event(),
        health(),
    )


def test_open_attempt_is_preserved_without_inventing_content_access() -> None:
    result = normalize_filesystem_open_operations(
        run_id=RUN_ID, artifact_id=ARTIFACT, records=stream()
    )

    assert len(result) == 1
    record = result[0]
    assert record.operation.value == "filesystem.open"
    assert record.outcome is FilesystemOperationOutcome.SUCCEEDED
    assert record.access_modes == (FilesystemAccessMode.READ,)
    assert "read-content" not in encode_filesystem_operation_record(record).decode()
    assert record.resource.canonical_identity == record.resource.observed_identity
    assert record.resource.observed_identity.startswith(
        "linux-filesystem-object-sha256:"
    )
    assert record.initiator.process_join_key.endswith(":1001")
    assert record.envelope.raw_evidence_references[0].record_locator == (
        "event-sequence:1"
    )


def test_exclusive_noncreation_request_survives_normalization_and_serialization():
    event = replace(open_event(), access_modes=(FilesystemAccessMode.WRITE, FilesystemAccessMode.EXCLUSIVE))
    record = normalize_filesystem_open_operations(run_id=RUN_ID, artifact_id=ARTIFACT, records=stream(event))[0]
    assert decode_filesystem_operation_record(encode_filesystem_operation_record(record)) == record
    assert set(record.access_modes) == {FilesystemAccessMode.WRITE, FilesystemAccessMode.EXCLUSIVE}
    assert FilesystemAccessMode.CREATE not in record.access_modes


def test_path_only_failure_remains_path_only_and_retains_errno() -> None:
    target = FilesystemObjectReference(
        FilesystemReferenceRole.TARGET,
        FilesystemPathObservation(
            FilesystemPathResolution.USER_RELATIVE, b"missing", -100, False
        ),
        None,
    )
    event = replace(
        open_event(),
        outcome=FilesystemOperationOutcome.FAILED,
        errno=2,
        references=(target,),
    )

    record = normalize_filesystem_open_operations(
        run_id=RUN_ID, artifact_id=ARTIFACT, records=stream(event)
    )[0]

    assert record.native_errno == 2
    assert record.resource.canonical_identity is None
    assert record.resource.observed_identity.startswith("filesystem-path-sha256:")
    assert record.resource.reference.path.path == b"missing"


def test_normalizer_requires_clean_terminal_evidence() -> None:
    failed = replace(
        health(),
        status=FilesystemSensorStatus.FAILED,
        error_code="ring-reservation-loss",
        ring_events_submitted=0,
        ring_reservation_failures=1,
        userspace_events_received=0,
        events_written=0,
    )
    with pytest.raises(FilesystemOperationNormalizationError, match="clean stopped"):
        normalize_filesystem_open_operations(
            run_id=RUN_ID,
            artifact_id=ARTIFACT,
            records=(context(), health(FilesystemSensorStatus.STARTED), failed),
        )


def test_operation_jsonl_round_trip_preserves_non_utf8_bytes(tmp_path: Path) -> None:
    target = replace(
        open_event().references[0],
        path=replace(open_event().references[0].path, path=b"/scratch/\xff-input"),
    )
    event = replace(open_event(), references=(target,))
    records = normalize_filesystem_open_operations(
        run_id=RUN_ID, artifact_id=ARTIFACT, records=stream(event)
    )
    encoded = encode_filesystem_operation_record(records[0])

    assert decode_filesystem_operation_record(encoded) == records[0]
    destination = tmp_path / "filesystem-operations.jsonl"
    write_filesystem_operation_stream(
        destination, records, expected_run_id=RUN_ID
    )
    assert read_filesystem_operation_stream(
        destination, expected_run_id=RUN_ID
    ) == records
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_filesystem_operation_stream(
            destination, records, expected_run_id=RUN_ID
        )


def test_tampering_with_semantic_content_breaks_record_identity() -> None:
    record = normalize_filesystem_open_operations(
        run_id=RUN_ID, artifact_id=ARTIFACT, records=stream()
    )[0]
    data = json.loads(encode_filesystem_operation_record(record))
    data["payload"]["native_errno"] = 2
    data["payload"]["outcome"] = "failed"
    tampered = (
        json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()

    with pytest.raises(FilesystemOperationDecodeError, match="identity"):
        decode_filesystem_operation_record(tampered)
