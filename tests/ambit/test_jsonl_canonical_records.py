from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.binding_records import BindingRecord, BindingStatus
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import (
    CorrelationStatus,
    DecisionSource,
    DecisionSourceType,
    InitiatorReference,
    InitiatorType,
    Operation,
    OperationOutcome,
    OperationRecord,
    ResourceReference,
    ResourceType,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.runtime_relationship_records import (
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)
from src.ambit.schemas.sensor_health_records import (
    LossReportingState,
    SensorHealthRecord,
    SensorHealthStatus,
    SensorInstanceReference,
    SensorLossReport,
)
from src.ambit.schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V02,
    SlurmJobState,
    StateChangeRecord,
    StateEvidenceKind,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    WorkflowStageV02,
)
from src.ambit.storage.jsonl_canonical_records import (
    CanonicalRecordDecodeError,
    CanonicalRecordStreamAlreadyExistsError,
    CanonicalRecordStreamValidationError,
    decode_canonical_record_line,
    encode_canonical_record,
    read_canonical_record_stream,
    write_canonical_record_stream,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
OTHER_RUN_ID = "ff253a21-f2ad-4bca-91db-52802b976db8"
IDS = {
    "operation": "record-sha256:" + "a" * 64,
    "binding": "record-sha256:" + "b" * 64,
    "state": "record-sha256:" + "c" * 64,
    "health": "record-sha256:" + "d" * 64,
    "runtime_relationship": "record-sha256:" + "e" * 64,
}


def envelope(
    record_type: RecordType,
    schema_version: str,
    record_id: str,
    *,
    run_id: str = RUN_ID,
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=record_id,
        run_id=run_id,
        producer_id="pilot-normalizer",
        producer_version="0.1",
        raw_evidence_references=(
            RawEvidenceReference("z-source", "line:2"),
            RawEvidenceReference("a-source", "line:1"),
        ),
        observed_wall_time_utc=datetime(
            2026, 9, 29, 10, 0, tzinfo=timezone.utc
        ),
        observed_monotonic_time_ns=100,
        source_host="compute-01",
        source_sequence=7,
        clock_uncertainty_ns=1_000,
    )


def operation(*, run_id: str = RUN_ID) -> OperationRecord:
    return OperationRecord(
        envelope=envelope(
            RecordType.OPERATION,
            "ambit.operation/v0.1",
            IDS["operation"],
            run_id=run_id,
        ),
        initiator=InitiatorReference(
            InitiatorType.CONTROLLER, "pid:901", "controller:C1"
        ),
        operation=Operation.SCHEDULER_SUBMIT,
        resource=ResourceReference(
            ResourceType.SCHEDULER, "slurm", "scheduler:cluster-a"
        ),
        outcome=OperationOutcome.SUCCEEDED,
        result_code=None,
        decision_source=DecisionSource(
            DecisionSourceType.DETERMINISTIC_RULE, "submit-once"
        ),
        correlation_status=CorrelationStatus.SINGLE_SOURCE,
        possible_duplicate_group_id=None,
    )


def binding() -> BindingRecord:
    return BindingRecord(
        envelope=envelope(
            RecordType.BINDING,
            "ambit.binding/v0.1",
            IDS["binding"],
        ),
        binding_key="worker_job",
        resource=ResourceReference(ResourceType.SLURM_JOB, "job:4182", None),
        status=BindingStatus.CLAIMED,
        claimant=InitiatorReference(
            InitiatorType.CONTROLLER, "pid:901", "controller:C1"
        ),
        confirmation_rule=None,
        supporting_record_ids=(),
        conflicting_record_ids=(),
        supersedes_record_id=None,
    )


def state_change() -> StateChangeRecord:
    return StateChangeRecord(
        envelope=envelope(
            RecordType.STATE_CHANGE,
            "ambit.state-change/v0.1",
            IDS["state"],
        ),
        subject=StateSubjectReference(
            StateSubjectType.SLURM_JOB,
            "job:4182",
            "slurm-job:cluster-a:4182",
        ),
        state_family=StateFamily.SLURM_JOB,
        previous_state=SlurmJobState.PENDING,
        new_state=SlurmJobState.RUNNING,
        evidence_kind=StateEvidenceKind.OBSERVED,
        proposer=None,
        native_state="RUNNING",
    )


def workflow_state_change_v02() -> StateChangeRecord:
    return StateChangeRecord(
        envelope=envelope(
            RecordType.STATE_CHANGE,
            STATE_CHANGE_SCHEMA_V02,
            "record-sha256:" + "f" * 64,
        ),
        subject=StateSubjectReference(
            StateSubjectType.RUN,
            RUN_ID,
            f"run:{RUN_ID}",
        ),
        state_family=StateFamily.WORKFLOW,
        previous_state=WorkflowStageV02.DIAGNOSE,
        new_state=WorkflowStageV02.RETRY,
        evidence_kind=StateEvidenceKind.PROPOSED,
        proposer=InitiatorReference(
            InitiatorType.CONTROLLER,
            "pid:901",
            "controller:C1",
        ),
        native_state=None,
    )


def sensor_health() -> SensorHealthRecord:
    return SensorHealthRecord(
        envelope=envelope(
            RecordType.SENSOR_HEALTH,
            "ambit.sensor-health/v0.1",
            IDS["health"],
        ),
        sensor_instance=SensorInstanceReference(
            VersionedReference("filesystem-primary", "0.1"),
            "sensor-instance:compute-01:47",
        ),
        status=SensorHealthStatus.STOPPED,
        loss_report=SensorLossReport(
            LossReportingState.REPORTED, 0, 120
        ),
        error_code=None,
    )


def runtime_relationship() -> RuntimeRelationshipRecord:
    return RuntimeRelationshipRecord(
        envelope=envelope(
            RecordType.RUNTIME_RELATIONSHIP,
            "ambit.runtime-relationship/v0.1",
            IDS["runtime_relationship"],
        ),
        subject=RuntimeEntityReference(
            RuntimeEntityType.SLURM_JOB,
            "job:4182",
            "slurm-job:cluster-a:4182",
        ),
        relationship=RuntimeRelationship.SCHEDULED_ON,
        object=RuntimeEntityReference(
            RuntimeEntityType.COMPUTE_NODE,
            "compute-01",
            "compute-node:cluster-a:compute-01",
        ),
    )


def records() -> tuple[object, ...]:
    return (
        runtime_relationship(),
        sensor_health(),
        state_change(),
        binding(),
        operation(),
    )


@pytest.mark.parametrize(
    "record",
    [
        operation(),
        binding(),
        state_change(),
        sensor_health(),
        runtime_relationship(),
    ],
)
def test_each_canonical_record_round_trips_without_type_loss(record: object) -> None:
    encoded = encode_canonical_record(record)

    assert decode_canonical_record_line(encoded) == record
    assert type(decode_canonical_record_line(encoded)) is type(record)


def test_v02_workflow_state_round_trips_without_v01_coercion() -> None:
    record = workflow_state_change_v02()
    decoded = decode_canonical_record_line(encode_canonical_record(record))

    assert decoded == record
    assert decoded.new_state is WorkflowStageV02.RETRY


def test_line_has_exact_envelope_and_payload_structure() -> None:
    decoded = json.loads(encode_canonical_record(operation()))

    assert set(decoded) == {"envelope", "payload"}
    assert decoded["envelope"]["record_type"] == "operation"
    assert decoded["payload"]["result_code"] is None
    assert decoded["payload"]["possible_duplicate_group_id"] is None


def test_runtime_relationship_payload_is_explicit_and_canonical() -> None:
    decoded = json.loads(encode_canonical_record(runtime_relationship()))

    assert decoded["payload"] == {
        "object": {
            "canonical_identity": "compute-node:cluster-a:compute-01",
            "entity_type": "compute-node",
            "observed_identity": "compute-01",
        },
        "relationship": "scheduled-on",
        "subject": {
            "canonical_identity": "slurm-job:cluster-a:4182",
            "entity_type": "slurm-job",
            "observed_identity": "job:4182",
        },
    }


def test_timestamp_and_json_encoding_are_canonical() -> None:
    encoded = encode_canonical_record(operation())
    decoded = json.loads(encoded)

    assert decoded["envelope"]["observed_wall_time_utc"] == "2026-09-29T10:00:00Z"
    assert encoded.endswith(b"\n")
    assert b" " not in encoded


def test_envelope_provenance_round_trips_completely() -> None:
    decoded = decode_canonical_record_line(encode_canonical_record(operation()))

    assert decoded.envelope == operation().envelope


def test_stream_is_sorted_by_record_id_and_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "canonical-records.jsonl"

    write_canonical_record_stream(path, records(), expected_run_id=RUN_ID)
    decoded = read_canonical_record_stream(path, expected_run_id=RUN_ID)

    assert [item.envelope.record_id for item in decoded] == sorted(IDS.values())
    assert set(decoded) == set(records())


def test_same_record_set_has_identical_bytes_regardless_of_input_order(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"

    write_canonical_record_stream(first, records(), expected_run_id=RUN_ID)
    write_canonical_record_stream(
        second, tuple(reversed(records())), expected_run_id=RUN_ID
    )

    assert first.read_bytes() == second.read_bytes()


def test_empty_stream_is_valid_and_deterministic(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"

    write_canonical_record_stream(path, (), expected_run_id=RUN_ID)

    assert path.read_bytes() == b""
    assert read_canonical_record_stream(path, expected_run_id=RUN_ID) == ()


def test_writer_never_overwrites_existing_stream(tmp_path: Path) -> None:
    path = tmp_path / "canonical-records.jsonl"
    path.write_bytes(b"original")

    with pytest.raises(CanonicalRecordStreamAlreadyExistsError):
        write_canonical_record_stream(path, records(), expected_run_id=RUN_ID)

    assert path.read_bytes() == b"original"


def test_writer_requires_existing_parent(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "canonical-records.jsonl"

    with pytest.raises(FileNotFoundError):
        write_canonical_record_stream(path, records(), expected_run_id=RUN_ID)

    assert not path.parent.exists()


def test_writer_rejects_record_from_another_run(tmp_path: Path) -> None:
    path = tmp_path / "canonical-records.jsonl"

    with pytest.raises(CanonicalRecordStreamValidationError, match="run_id"):
        write_canonical_record_stream(
            path, (operation(run_id=OTHER_RUN_ID),), expected_run_id=RUN_ID
        )

    assert not path.exists()


def test_writer_rejects_duplicate_record_identity(tmp_path: Path) -> None:
    path = tmp_path / "canonical-records.jsonl"
    value = operation()

    with pytest.raises(CanonicalRecordStreamValidationError, match="duplicate"):
        write_canonical_record_stream(
            path, (value, value), expected_run_id=RUN_ID
        )


def test_encoder_rejects_noncanonical_record_type() -> None:
    with pytest.raises(CanonicalRecordStreamValidationError, match="record type"):
        encode_canonical_record({"not": "a record"})


def rewrite_line(path: Path, mutate: object) -> None:
    data = json.loads(encode_canonical_record(operation()))
    mutate(data)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda data: data.update({"extra": 1}), "unexpected fields"),
        (lambda data: data.pop("payload"), "missing fields"),
        (lambda data: data["envelope"].update({"extra": 1}), "unexpected fields"),
        (lambda data: data["payload"].update({"extra": 1}), "unexpected fields"),
        (
            lambda data: data["envelope"].update(
                {"schema_version": "ambit.operation/v9.9"}
            ),
            "schema_version",
        ),
        (lambda data: data["payload"].update({"outcome": "maybe"}), "outcome"),
    ],
)
def test_reader_rejects_invalid_or_unknown_fields(
    tmp_path: Path, mutate: object, message: str
) -> None:
    path = tmp_path / "invalid.jsonl"
    rewrite_line(path, mutate)

    with pytest.raises(CanonicalRecordDecodeError, match=message):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_reports_malformed_json_line_number(tmp_path: Path) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_bytes(encode_canonical_record(operation()) + b"{not-json\n")

    with pytest.raises(CanonicalRecordDecodeError, match="line 2"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_blank_lines_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_bytes(encode_canonical_record(operation()) + b"\n")

    with pytest.raises(CanonicalRecordDecodeError, match="blank.*line 2"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_nonobject_line(tmp_path: Path) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_text("[]\n", encoding="utf-8")

    with pytest.raises(CanonicalRecordDecodeError, match="object.*line 1"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_invalid_utf8_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_bytes(encode_canonical_record(operation()) + b"\xff\n")

    with pytest.raises(CanonicalRecordDecodeError, match="UTF-8.*line 2"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_record_from_another_run_with_line_number(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_bytes(encode_canonical_record(operation(run_id=OTHER_RUN_ID)))

    with pytest.raises(CanonicalRecordDecodeError, match="run_id.*line 1"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_duplicate_record_identity_with_line_number(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid.jsonl"
    encoded = encode_canonical_record(operation())
    path.write_bytes(encoded + encoded)

    with pytest.raises(CanonicalRecordDecodeError, match="duplicate.*line 2"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)


def test_reader_rejects_noncanonical_record_order(tmp_path: Path) -> None:
    path = tmp_path / "invalid.jsonl"
    path.write_bytes(
        encode_canonical_record(sensor_health())
        + encode_canonical_record(operation())
    )

    with pytest.raises(CanonicalRecordDecodeError, match="record_id order.*line 2"):
        read_canonical_record_stream(path, expected_run_id=RUN_ID)
