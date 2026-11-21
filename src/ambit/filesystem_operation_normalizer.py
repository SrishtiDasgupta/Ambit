"""Conservative normalization of sealed filesystem open observations."""

from __future__ import annotations

from collections.abc import Iterable

from .identifiers import RawEvidenceReference, canonical_record_id
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.filesystem_operation_records import (
    FILESYSTEM_OPERATION_SCHEMA_V02,
    CanonicalFilesystemOperation,
    FilesystemOpenOperationRecord,
    FilesystemOperationInitiator,
    FilesystemOperationResource,
    derive_filesystem_resource_identity,
    derive_filesystem_task_observed_identity,
    filesystem_open_operation_identity_content,
)
from .schemas.filesystem_sensor_records import (
    FilesystemObjectReference,
    FilesystemOperation,
    FilesystemOperationEvent,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorStatus,
)
from .storage.jsonl_filesystem_sensor_records import validate_filesystem_sensor_stream


FILESYSTEM_OPEN_NORMALIZER_ID = "filesystem-open-normalizer"
FILESYSTEM_OPEN_NORMALIZER_VERSION = "0.1"


class FilesystemOperationNormalizationError(ValueError):
    """Raised when raw evidence cannot support canonical open operations."""


def _initiator(
    context: FilesystemSensorContext,
    event: FilesystemOperationEvent,
) -> FilesystemOperationInitiator:
    common = event.common
    identity = derive_filesystem_task_observed_identity(
        boot_id=context.boot_id,
        tgid=common.tgid,
        tid=common.pid,
        cgroup_id=common.cgroup_id,
        uid=common.uid,
        gid=common.gid,
        comm=common.comm,
        source_sequence=common.sequence,
    )
    return FilesystemOperationInitiator(
        boot_id=context.boot_id,
        tgid=common.tgid,
        tid=common.pid,
        cgroup_id=common.cgroup_id,
        uid=common.uid,
        gid=common.gid,
        comm=common.comm,
        observed_identity=identity,
        process_join_key=f"linux-process-join:{context.boot_id}:{common.tgid}",
    )


def _resource(
    context: FilesystemSensorContext,
    reference: FilesystemObjectReference,
) -> FilesystemOperationResource:
    observed, canonical = derive_filesystem_resource_identity(
        boot_id=context.boot_id,
        reference=reference,
    )
    return FilesystemOperationResource(observed, canonical, reference)


def normalize_filesystem_open_event(
    *,
    run_id: str,
    artifact_id: str,
    context: FilesystemSensorContext,
    record: FilesystemOperationEvent,
) -> FilesystemOpenOperationRecord:
    """Project one positive retained observation without making a coverage claim."""

    if record.operation is not FilesystemOperation.OPEN:
        raise FilesystemOperationNormalizationError(
            "normalizer supports only filesystem open observations"
        )
    if len(record.references) != 1:
        raise FilesystemOperationNormalizationError(
            "filesystem open must have exactly one target"
        )
    evidence = (
        RawEvidenceReference(
            artifact_id,
            f"event-sequence:{record.common.sequence}",
        ),
    )
    initiator = _initiator(context, record)
    resource = _resource(context, record.references[0])
    access_modes = tuple(item.value for item in record.access_modes)
    content = filesystem_open_operation_identity_content(
        initiator=initiator,
        resource=resource,
        outcome=record.outcome.value,
        native_errno=record.errno,
        access_modes=access_modes,
        source_observation=record.source,
        boot_ns=record.common.boot_ns,
        source_host=context.node_name,
        source_sequence=record.common.sequence,
    )
    record_id = canonical_record_id(
        schema_version=FILESYSTEM_OPERATION_SCHEMA_V02,
        producer_version=FILESYSTEM_OPEN_NORMALIZER_VERSION,
        content=content,
        evidence=evidence,
    )
    return FilesystemOpenOperationRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version=FILESYSTEM_OPERATION_SCHEMA_V02,
            record_type=RecordType.OPERATION,
            record_id=record_id,
            run_id=run_id,
            producer_id=FILESYSTEM_OPEN_NORMALIZER_ID,
            producer_version=FILESYSTEM_OPEN_NORMALIZER_VERSION,
            raw_evidence_references=evidence,
            observed_monotonic_time_ns=record.common.boot_ns,
            source_host=context.node_name,
            source_sequence=record.common.sequence,
        ),
        initiator=initiator,
        operation=CanonicalFilesystemOperation.OPEN,
        resource=resource,
        outcome=record.outcome,
        native_errno=record.errno,
        access_modes=record.access_modes,
        source_observation=record.source,
    )


def normalize_filesystem_open_operations(
    *,
    run_id: str,
    artifact_id: str,
    records: Iterable[FilesystemSensorRecord],
) -> tuple[FilesystemOpenOperationRecord, ...]:
    """Normalize every event in one clean terminal stream without strengthening it."""

    if not isinstance(run_id, str) or not run_id.strip():
        raise FilesystemOperationNormalizationError("run_id must be non-empty")
    if not isinstance(artifact_id, str) or not artifact_id.strip():
        raise FilesystemOperationNormalizationError("artifact_id must be non-empty")
    try:
        stream = validate_filesystem_sensor_stream(records, require_terminal=True)
    except ValueError as exc:
        raise FilesystemOperationNormalizationError(
            "filesystem stream is invalid"
        ) from exc
    context = stream[0]
    terminal = stream[-1]
    assert isinstance(context, FilesystemSensorContext)
    if (
        not isinstance(terminal, FilesystemSensorHealth)
        or terminal.status is not FilesystemSensorStatus.STOPPED
    ):
        raise FilesystemOperationNormalizationError(
            "normalization requires clean stopped health"
        )

    result: list[FilesystemOpenOperationRecord] = []
    for record in stream:
        if not isinstance(record, FilesystemOperationEvent):
            continue
        result.append(normalize_filesystem_open_event(
            run_id=run_id, artifact_id=artifact_id, context=context, record=record,
        ))
    if len(result) != terminal.events_written:
        raise FilesystemOperationNormalizationError(
            "normalized count disagrees with terminal health"
        )
    return tuple(result)
