"""Deterministic JSONL codec for sealed AMBIT canonical-record streams."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Type, TypeVar, Union

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.binding_records import (
    BINDING_SCHEMA_V01,
    BindingRecord,
    BindingStatus,
)
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import (
    OPERATION_SCHEMA_V01,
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
    RUNTIME_RELATIONSHIP_SCHEMA_V01,
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)
from src.ambit.schemas.sensor_health_records import (
    SENSOR_HEALTH_SCHEMA_V01,
    LossReportingState,
    SensorHealthRecord,
    SensorHealthStatus,
    SensorInstanceReference,
    SensorLossReport,
)
from src.ambit.schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V01,
    STATE_CHANGE_SCHEMA_V02,
    ContainerState,
    ProcessState,
    SlurmJobState,
    StateChangeRecord,
    StateEvidenceKind,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStage,
    WorkflowStageV02,
)


CanonicalRecord = Union[
    OperationRecord,
    BindingRecord,
    StateChangeRecord,
    SensorHealthRecord,
    RuntimeRelationshipRecord,
]
EnumValue = TypeVar("EnumValue")


class CanonicalRecordStreamValidationError(ValueError):
    """Raised before writing a canonical-record stream with invalid contents."""


class CanonicalRecordDecodeError(ValueError):
    """Raised when a JSONL line cannot be decoded under its exact schema."""


class CanonicalRecordStreamAlreadyExistsError(FileExistsError):
    """Raised when immutable stream publication would overwrite a path."""


_ENVELOPE_FIELDS = {
    "schema_version",
    "record_type",
    "record_id",
    "run_id",
    "producer_id",
    "producer_version",
    "raw_evidence_references",
    "observed_wall_time_utc",
    "observed_monotonic_time_ns",
    "source_host",
    "source_sequence",
    "clock_uncertainty_ns",
    "cause_record_ids",
}


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any, field_name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.endswith("Z"):
        raise CanonicalRecordDecodeError(
            f"{field_name} must be a canonical UTC timestamp or null"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise CanonicalRecordDecodeError(
            f"invalid {field_name}: {value!r}"
        ) from exc
    if _timestamp(parsed) != value:
        raise CanonicalRecordDecodeError(
            f"{field_name} is not canonically encoded"
        )
    return parsed


def _exact_fields(
    data: Mapping[str, Any], expected: set[str], context: str
) -> None:
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise CanonicalRecordDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise CanonicalRecordDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise CanonicalRecordDecodeError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise CanonicalRecordDecodeError(f"{context} must be an array")
    return value


def _enum(enum_type: Type[EnumValue], value: Any, field_name: str) -> EnumValue:
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise CanonicalRecordDecodeError(
            f"invalid {field_name}: {value!r}"
        ) from exc


def _raw_reference_to_data(value: RawEvidenceReference) -> dict[str, str]:
    return {
        "artifact_id": value.artifact_id,
        "record_locator": value.record_locator,
    }


def _raw_reference_from_data(value: Any) -> RawEvidenceReference:
    data = _mapping(value, "raw evidence reference")
    _exact_fields(
        data, {"artifact_id", "record_locator"}, "raw evidence reference"
    )
    return RawEvidenceReference(data["artifact_id"], data["record_locator"])


def _versioned_reference_to_data(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _versioned_reference_from_data(
    value: Any, context: str
) -> VersionedReference:
    data = _mapping(value, context)
    _exact_fields(data, {"identifier", "version"}, context)
    return VersionedReference(data["identifier"], data["version"])


def _initiator_to_data(value: InitiatorReference) -> dict[str, Any]:
    return {
        "initiator_type": value.initiator_type.value,
        "observed_identity": value.observed_identity,
        "canonical_identity": value.canonical_identity,
    }


def _initiator_from_data(value: Any) -> InitiatorReference:
    data = _mapping(value, "initiator")
    _exact_fields(
        data,
        {"initiator_type", "observed_identity", "canonical_identity"},
        "initiator",
    )
    return InitiatorReference(
        initiator_type=_enum(
            InitiatorType, data["initiator_type"], "initiator_type"
        ),
        observed_identity=data["observed_identity"],
        canonical_identity=data["canonical_identity"],
    )


def _resource_to_data(value: ResourceReference) -> dict[str, Any]:
    return {
        "resource_type": value.resource_type.value,
        "observed_identity": value.observed_identity,
        "canonical_identity": value.canonical_identity,
    }


def _resource_from_data(value: Any) -> ResourceReference:
    data = _mapping(value, "resource")
    _exact_fields(
        data,
        {"resource_type", "observed_identity", "canonical_identity"},
        "resource",
    )
    return ResourceReference(
        resource_type=_enum(ResourceType, data["resource_type"], "resource_type"),
        observed_identity=data["observed_identity"],
        canonical_identity=data["canonical_identity"],
    )


def _envelope_to_data(value: CanonicalRecordEnvelope) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "record_type": value.record_type.value,
        "record_id": value.record_id,
        "run_id": value.run_id,
        "producer_id": value.producer_id,
        "producer_version": value.producer_version,
        "raw_evidence_references": [
            _raw_reference_to_data(item)
            for item in value.raw_evidence_references
        ],
        "observed_wall_time_utc": (
            _timestamp(value.observed_wall_time_utc)
            if value.observed_wall_time_utc is not None
            else None
        ),
        "observed_monotonic_time_ns": value.observed_monotonic_time_ns,
        "source_host": value.source_host,
        "source_sequence": value.source_sequence,
        "clock_uncertainty_ns": value.clock_uncertainty_ns,
        "cause_record_ids": list(value.cause_record_ids),
    }


def _envelope_from_data(value: Any) -> CanonicalRecordEnvelope:
    data = _mapping(value, "envelope")
    _exact_fields(data, _ENVELOPE_FIELDS, "envelope")
    return CanonicalRecordEnvelope(
        schema_version=data["schema_version"],
        record_type=_enum(RecordType, data["record_type"], "record_type"),
        record_id=data["record_id"],
        run_id=data["run_id"],
        producer_id=data["producer_id"],
        producer_version=data["producer_version"],
        raw_evidence_references=tuple(
            _raw_reference_from_data(item)
            for item in _list(
                data["raw_evidence_references"], "raw_evidence_references"
            )
        ),
        observed_wall_time_utc=_parse_timestamp(
            data["observed_wall_time_utc"], "observed_wall_time_utc"
        ),
        observed_monotonic_time_ns=data["observed_monotonic_time_ns"],
        source_host=data["source_host"],
        source_sequence=data["source_sequence"],
        clock_uncertainty_ns=data["clock_uncertainty_ns"],
        cause_record_ids=tuple(
            _list(data["cause_record_ids"], "cause_record_ids")
        ),
    )


_OPERATION_FIELDS = {
    "initiator",
    "operation",
    "resource",
    "outcome",
    "result_code",
    "decision_source",
    "correlation_status",
    "possible_duplicate_group_id",
}


def _operation_payload(value: OperationRecord) -> dict[str, Any]:
    return {
        "initiator": _initiator_to_data(value.initiator),
        "operation": value.operation.value,
        "resource": _resource_to_data(value.resource),
        "outcome": value.outcome.value,
        "result_code": value.result_code,
        "decision_source": (
            {
                "source_type": value.decision_source.source_type.value,
                "identity": value.decision_source.identity,
            }
            if value.decision_source is not None
            else None
        ),
        "correlation_status": value.correlation_status.value,
        "possible_duplicate_group_id": value.possible_duplicate_group_id,
    }


def _operation_from_data(
    envelope: CanonicalRecordEnvelope, value: Any
) -> OperationRecord:
    data = _mapping(value, "operation payload")
    _exact_fields(data, _OPERATION_FIELDS, "operation payload")
    decision_data = data["decision_source"]
    decision_source = None
    if decision_data is not None:
        decision = _mapping(decision_data, "decision_source")
        _exact_fields(decision, {"source_type", "identity"}, "decision_source")
        decision_source = DecisionSource(
            _enum(
                DecisionSourceType,
                decision["source_type"],
                "decision_source.source_type",
            ),
            decision["identity"],
        )
    return OperationRecord(
        envelope=envelope,
        initiator=_initiator_from_data(data["initiator"]),
        operation=_enum(Operation, data["operation"], "operation"),
        resource=_resource_from_data(data["resource"]),
        outcome=_enum(OperationOutcome, data["outcome"], "outcome"),
        result_code=data["result_code"],
        decision_source=decision_source,
        correlation_status=_enum(
            CorrelationStatus,
            data["correlation_status"],
            "correlation_status",
        ),
        possible_duplicate_group_id=data["possible_duplicate_group_id"],
    )


_BINDING_FIELDS = {
    "binding_key",
    "resource",
    "status",
    "claimant",
    "confirmation_rule",
    "supporting_record_ids",
    "conflicting_record_ids",
    "supersedes_record_id",
}


def _binding_payload(value: BindingRecord) -> dict[str, Any]:
    return {
        "binding_key": value.binding_key,
        "resource": _resource_to_data(value.resource),
        "status": value.status.value,
        "claimant": (
            _initiator_to_data(value.claimant)
            if value.claimant is not None
            else None
        ),
        "confirmation_rule": (
            _versioned_reference_to_data(value.confirmation_rule)
            if value.confirmation_rule is not None
            else None
        ),
        "supporting_record_ids": list(value.supporting_record_ids),
        "conflicting_record_ids": list(value.conflicting_record_ids),
        "supersedes_record_id": value.supersedes_record_id,
    }


def _binding_from_data(
    envelope: CanonicalRecordEnvelope, value: Any
) -> BindingRecord:
    data = _mapping(value, "binding payload")
    _exact_fields(data, _BINDING_FIELDS, "binding payload")
    return BindingRecord(
        envelope=envelope,
        binding_key=data["binding_key"],
        resource=_resource_from_data(data["resource"]),
        status=_enum(BindingStatus, data["status"], "status"),
        claimant=(
            _initiator_from_data(data["claimant"])
            if data["claimant"] is not None
            else None
        ),
        confirmation_rule=(
            _versioned_reference_from_data(
                data["confirmation_rule"], "confirmation_rule"
            )
            if data["confirmation_rule"] is not None
            else None
        ),
        supporting_record_ids=tuple(
            _list(data["supporting_record_ids"], "supporting_record_ids")
        ),
        conflicting_record_ids=tuple(
            _list(data["conflicting_record_ids"], "conflicting_record_ids")
        ),
        supersedes_record_id=data["supersedes_record_id"],
    )


_STATE_FIELDS = {
    "subject",
    "state_family",
    "previous_state",
    "new_state",
    "evidence_kind",
    "proposer",
    "native_state",
}


_STATE_TYPE_BY_FAMILY = {
    StateFamily.WORKFLOW: WorkflowStage,
    StateFamily.SLURM_JOB: SlurmJobState,
    StateFamily.CONTAINER: ContainerState,
    StateFamily.PROCESS: ProcessState,
    StateFamily.TASK_RESULT: TaskResultState,
}


def _state_payload(value: StateChangeRecord) -> dict[str, Any]:
    return {
        "subject": {
            "subject_type": value.subject.subject_type.value,
            "observed_identity": value.subject.observed_identity,
            "canonical_identity": value.subject.canonical_identity,
        },
        "state_family": value.state_family.value,
        "previous_state": (
            value.previous_state.value if value.previous_state is not None else None
        ),
        "new_state": value.new_state.value,
        "evidence_kind": value.evidence_kind.value,
        "proposer": (
            _initiator_to_data(value.proposer)
            if value.proposer is not None
            else None
        ),
        "native_state": value.native_state,
    }


def _state_from_data(
    envelope: CanonicalRecordEnvelope, value: Any
) -> StateChangeRecord:
    data = _mapping(value, "state-change payload")
    _exact_fields(data, _STATE_FIELDS, "state-change payload")
    subject_data = _mapping(data["subject"], "subject")
    _exact_fields(
        subject_data,
        {"subject_type", "observed_identity", "canonical_identity"},
        "subject",
    )
    family = _enum(StateFamily, data["state_family"], "state_family")
    state_type = (
        WorkflowStageV02
        if family is StateFamily.WORKFLOW
        and envelope.schema_version == STATE_CHANGE_SCHEMA_V02
        else _STATE_TYPE_BY_FAMILY[family]
    )
    return StateChangeRecord(
        envelope=envelope,
        subject=StateSubjectReference(
            _enum(
                StateSubjectType,
                subject_data["subject_type"],
                "subject_type",
            ),
            subject_data["observed_identity"],
            subject_data["canonical_identity"],
        ),
        state_family=family,
        previous_state=(
            _enum(state_type, data["previous_state"], "previous_state")
            if data["previous_state"] is not None
            else None
        ),
        new_state=_enum(state_type, data["new_state"], "new_state"),
        evidence_kind=_enum(
            StateEvidenceKind, data["evidence_kind"], "evidence_kind"
        ),
        proposer=(
            _initiator_from_data(data["proposer"])
            if data["proposer"] is not None
            else None
        ),
        native_state=data["native_state"],
    )


_HEALTH_FIELDS = {
    "sensor_instance",
    "status",
    "loss_report",
    "error_code",
}


def _health_payload(value: SensorHealthRecord) -> dict[str, Any]:
    return {
        "sensor_instance": {
            "sensor": _versioned_reference_to_data(value.sensor_instance.sensor),
            "instance_id": value.sensor_instance.instance_id,
        },
        "status": value.status.value,
        "loss_report": (
            {
                "reporting_state": value.loss_report.reporting_state.value,
                "cumulative_records_lost": (
                    value.loss_report.cumulative_records_lost
                ),
                "cumulative_records_emitted": (
                    value.loss_report.cumulative_records_emitted
                ),
            }
            if value.loss_report is not None
            else None
        ),
        "error_code": value.error_code,
    }


def _health_from_data(
    envelope: CanonicalRecordEnvelope, value: Any
) -> SensorHealthRecord:
    data = _mapping(value, "sensor-health payload")
    _exact_fields(data, _HEALTH_FIELDS, "sensor-health payload")
    instance_data = _mapping(data["sensor_instance"], "sensor_instance")
    _exact_fields(
        instance_data, {"sensor", "instance_id"}, "sensor_instance"
    )
    loss_report = None
    if data["loss_report"] is not None:
        loss_data = _mapping(data["loss_report"], "loss_report")
        _exact_fields(
            loss_data,
            {
                "reporting_state",
                "cumulative_records_lost",
                "cumulative_records_emitted",
            },
            "loss_report",
        )
        loss_report = SensorLossReport(
            _enum(
                LossReportingState,
                loss_data["reporting_state"],
                "reporting_state",
            ),
            loss_data["cumulative_records_lost"],
            loss_data["cumulative_records_emitted"],
        )
    return SensorHealthRecord(
        envelope=envelope,
        sensor_instance=SensorInstanceReference(
            _versioned_reference_from_data(
                instance_data["sensor"], "sensor"
            ),
            instance_data["instance_id"],
        ),
        status=_enum(SensorHealthStatus, data["status"], "status"),
        loss_report=loss_report,
        error_code=data["error_code"],
    )


_RUNTIME_RELATIONSHIP_FIELDS = {"subject", "relationship", "object"}
_RUNTIME_ENTITY_FIELDS = {
    "entity_type",
    "observed_identity",
    "canonical_identity",
}


def _runtime_entity_to_data(value: RuntimeEntityReference) -> dict[str, Any]:
    return {
        "entity_type": value.entity_type.value,
        "observed_identity": value.observed_identity,
        "canonical_identity": value.canonical_identity,
    }


def _runtime_entity_from_data(
    value: Any, context: str
) -> RuntimeEntityReference:
    data = _mapping(value, context)
    _exact_fields(data, _RUNTIME_ENTITY_FIELDS, context)
    return RuntimeEntityReference(
        entity_type=_enum(
            RuntimeEntityType,
            data["entity_type"],
            f"{context}.entity_type",
        ),
        observed_identity=data["observed_identity"],
        canonical_identity=data["canonical_identity"],
    )


def _runtime_relationship_payload(
    value: RuntimeRelationshipRecord,
) -> dict[str, Any]:
    return {
        "subject": _runtime_entity_to_data(value.subject),
        "relationship": value.relationship.value,
        "object": _runtime_entity_to_data(value.object),
    }


def _runtime_relationship_from_data(
    envelope: CanonicalRecordEnvelope, value: Any
) -> RuntimeRelationshipRecord:
    data = _mapping(value, "runtime-relationship payload")
    _exact_fields(
        data,
        _RUNTIME_RELATIONSHIP_FIELDS,
        "runtime-relationship payload",
    )
    return RuntimeRelationshipRecord(
        envelope=envelope,
        subject=_runtime_entity_from_data(data["subject"], "subject"),
        relationship=_enum(
            RuntimeRelationship,
            data["relationship"],
            "relationship",
        ),
        object=_runtime_entity_from_data(data["object"], "object"),
    )


def _record_to_data(record: CanonicalRecord) -> dict[str, Any]:
    if isinstance(record, OperationRecord):
        payload = _operation_payload(record)
    elif isinstance(record, BindingRecord):
        payload = _binding_payload(record)
    elif isinstance(record, StateChangeRecord):
        payload = _state_payload(record)
    elif isinstance(record, SensorHealthRecord):
        payload = _health_payload(record)
    elif isinstance(record, RuntimeRelationshipRecord):
        payload = _runtime_relationship_payload(record)
    else:
        raise CanonicalRecordStreamValidationError(
            f"unsupported canonical record type: {type(record).__name__}"
        )
    return {"envelope": _envelope_to_data(record.envelope), "payload": payload}


def encode_canonical_record(record: CanonicalRecord) -> bytes:
    """Encode one canonical record as one deterministic newline-terminated line."""

    data = _record_to_data(record)
    try:
        encoded = json.dumps(
            data,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise CanonicalRecordStreamValidationError(
            f"canonical record is not JSON encodable: {exc}"
        ) from exc
    return (encoded + "\n").encode("utf-8")


def decode_canonical_record_line(line: bytes | str) -> CanonicalRecord:
    """Decode one JSON object using the exact versioned record schema."""

    try:
        text = line.decode("utf-8") if isinstance(line, bytes) else line
    except UnicodeDecodeError as exc:
        raise CanonicalRecordDecodeError("record line is not valid UTF-8") from exc
    if not isinstance(text, str):
        raise CanonicalRecordDecodeError("record line must be bytes or text")
    if not text.strip():
        raise CanonicalRecordDecodeError("blank JSONL record")
    try:
        decoded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CanonicalRecordDecodeError("malformed JSON record") from exc

    try:
        root = _mapping(decoded, "record")
        _exact_fields(root, {"envelope", "payload"}, "record")
        envelope = _envelope_from_data(root["envelope"])
        key = (envelope.record_type, envelope.schema_version)
        if key == (RecordType.OPERATION, OPERATION_SCHEMA_V01):
            return _operation_from_data(envelope, root["payload"])
        if key == (RecordType.BINDING, BINDING_SCHEMA_V01):
            return _binding_from_data(envelope, root["payload"])
        if key in {
            (RecordType.STATE_CHANGE, STATE_CHANGE_SCHEMA_V01),
            (RecordType.STATE_CHANGE, STATE_CHANGE_SCHEMA_V02),
        }:
            return _state_from_data(envelope, root["payload"])
        if key == (RecordType.SENSOR_HEALTH, SENSOR_HEALTH_SCHEMA_V01):
            return _health_from_data(envelope, root["payload"])
        if key == (
            RecordType.RUNTIME_RELATIONSHIP,
            RUNTIME_RELATIONSHIP_SCHEMA_V01,
        ):
            return _runtime_relationship_from_data(envelope, root["payload"])
        raise CanonicalRecordDecodeError(
            "unsupported record_type/schema_version combination: "
            f"{envelope.record_type.value}/{envelope.schema_version}"
        )
    except CanonicalRecordDecodeError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise CanonicalRecordDecodeError(
            f"record violates its schema: {exc}"
        ) from exc


def _validate_stream_records(
    records: Iterable[CanonicalRecord], expected_run_id: str
) -> tuple[CanonicalRecord, ...]:
    if not isinstance(expected_run_id, str) or not expected_run_id.strip():
        raise CanonicalRecordStreamValidationError(
            "expected_run_id must be a non-empty string"
        )
    materialized = tuple(records)
    seen: set[str] = set()
    for record in materialized:
        if not isinstance(
            record,
            (
                OperationRecord,
                BindingRecord,
                StateChangeRecord,
                SensorHealthRecord,
                RuntimeRelationshipRecord,
            ),
        ):
            raise CanonicalRecordStreamValidationError(
                f"unsupported canonical record type: {type(record).__name__}"
            )
        if record.envelope.run_id != expected_run_id:
            raise CanonicalRecordStreamValidationError(
                f"record run_id does not match expected_run_id: "
                f"{record.envelope.run_id!r}"
            )
        if record.envelope.record_id in seen:
            raise CanonicalRecordStreamValidationError(
                f"duplicate record_id: {record.envelope.record_id}"
            )
        seen.add(record.envelope.record_id)
    return tuple(sorted(materialized, key=lambda item: item.envelope.record_id))


def write_canonical_record_stream(
    path: Path,
    records: Iterable[CanonicalRecord],
    *,
    expected_run_id: str,
) -> None:
    """Atomically publish a new deterministic per-run JSONL stream."""

    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    ordered = _validate_stream_records(records, expected_run_id)

    fd, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            for record in ordered:
                handle.write(encode_canonical_record(record))
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise CanonicalRecordStreamAlreadyExistsError(
                str(destination)
            ) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_canonical_record_stream(
    path: Path, *, expected_run_id: str
) -> tuple[CanonicalRecord, ...]:
    """Read and validate one sealed, canonically ordered per-run stream."""

    if not isinstance(expected_run_id, str) or not expected_run_id.strip():
        raise CanonicalRecordDecodeError(
            "expected_run_id must be a non-empty string"
        )
    payload = Path(path).read_bytes()
    records: list[CanonicalRecord] = []
    seen: set[str] = set()
    previous_id: str | None = None
    for line_number, raw_line in enumerate(payload.splitlines(), start=1):
        if not raw_line.strip():
            raise CanonicalRecordDecodeError(
                f"blank JSONL record at line {line_number}"
            )
        try:
            record = decode_canonical_record_line(raw_line)
        except CanonicalRecordDecodeError as exc:
            raise CanonicalRecordDecodeError(
                f"{exc} at line {line_number}"
            ) from exc
        record_id = record.envelope.record_id
        if record.envelope.run_id != expected_run_id:
            raise CanonicalRecordDecodeError(
                f"run_id mismatch at line {line_number}"
            )
        if record_id in seen:
            raise CanonicalRecordDecodeError(
                f"duplicate record_id at line {line_number}"
            )
        if previous_id is not None and record_id < previous_id:
            raise CanonicalRecordDecodeError(
                f"noncanonical record_id order at line {line_number}"
            )
        seen.add(record_id)
        previous_id = record_id
        records.append(record)
    return tuple(records)
