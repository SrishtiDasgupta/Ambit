"""Append-only production workflow evidence and canonical state source sealing."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .identifiers import RawEvidenceReference, canonical_record_id
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.operation_records import InitiatorReference, InitiatorType
from .schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V02,
    StateChangeRecord,
    StateEvidenceKind,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    StateValue,
    WorkflowStageV02,
)
from .schemas.workflow_state import WorkflowStateEvidenceDisposition
from .storage.jsonl_canonical_records import (
    decode_canonical_record_line,
    encode_canonical_record,
    write_canonical_record_stream,
)
from .workflow_state_reconstruction import (
    WorkflowStateReconstructionError,
    reconstruct_workflow_state,
)


PRODUCTION_WORKFLOW_STATE_SOURCE_SCHEMA_V01 = (
    "ambit.production-workflow-state-source/v0.1"
)
PRODUCTION_WORKFLOW_STATE_PRODUCER_ID_V01 = (
    "ambit-production-workflow-state-recorder"
)
PRODUCTION_WORKFLOW_STATE_PRODUCER_VERSION_V01 = "0.1"
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_BOOT_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_FILES = {
    "SHA256SUMS",
    "state-records.jsonl",
    "workflow-state-journal.jsonl",
    "workflow-state-source.json",
}
_PAYLOAD_FILES = _FILES - {"SHA256SUMS"}


class ProductionWorkflowStateSourceError(RuntimeError):
    """Raised when the production workflow source is incomplete or unsafe."""


@dataclass(frozen=True)
class ProductionWorkflowStateSourceConfiguration:
    """Frozen identity of one compute-node workflow-state recorder."""

    destination: Path
    run_id: str
    source_host: str
    boot_id: str
    controller: InitiatorReference
    clock_uncertainty_ns: int = 0

    def __post_init__(self) -> None:
        destination = Path(self.destination)
        if (
            not destination.is_absolute()
            or destination == Path("/")
            or ".." in destination.parts
        ):
            raise ProductionWorkflowStateSourceError(
                "workflow-state destination is invalid"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionWorkflowStateSourceError("workflow-state run ID is invalid")
        if not isinstance(self.source_host, str) or not self.source_host.strip():
            raise ProductionWorkflowStateSourceError(
                "workflow-state source host is invalid"
            )
        if not isinstance(self.boot_id, str) or _BOOT_ID.fullmatch(self.boot_id) is None:
            raise ProductionWorkflowStateSourceError(
                "workflow-state boot identity is invalid"
            )
        if (
            not isinstance(self.controller, InitiatorReference)
            or self.controller.initiator_type is not InitiatorType.CONTROLLER
        ):
            raise ProductionWorkflowStateSourceError(
                "workflow-state controller identity is invalid"
            )
        if (
            isinstance(self.clock_uncertainty_ns, bool)
            or not isinstance(self.clock_uncertainty_ns, int)
            or self.clock_uncertainty_ns < 0
        ):
            raise ProductionWorkflowStateSourceError(
                "workflow-state clock uncertainty is invalid"
            )

    @property
    def clock_domain_id(self) -> str:
        return f"boot:{self.boot_id}"

    @property
    def journal_artifact_id(self) -> str:
        return f"production-workflow-state-journal:{self.run_id}"


@dataclass(frozen=True)
class ProductionWorkflowStateSource:
    directory: Path
    run_id: str
    source_host: str
    clock_domain_id: str
    controller: InitiatorReference
    records: tuple[StateChangeRecord, ...]


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    except OSError as exc:
        raise ProductionWorkflowStateSourceError(
            f"cannot publish workflow-state artifact: {path.name}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _regular_bytes(path: Path, label: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_size < 1
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionWorkflowStateSourceError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionWorkflowStateSourceError(f"{label} changed while read")
    return payload


def _initiator(value: InitiatorReference | None) -> object:
    if value is None:
        return None
    return {
        "initiator_type": value.initiator_type.value,
        "observed_identity": value.observed_identity,
        "canonical_identity": value.canonical_identity,
    }


def _record_content(
    *,
    run_id: str,
    source_host: str,
    source_sequence: int,
    observed_monotonic_time_ns: int,
    clock_uncertainty_ns: int,
    cause_record_ids: tuple[str, ...],
    subject: StateSubjectReference,
    state_family: StateFamily,
    previous_state: StateValue | None,
    new_state: StateValue,
    evidence_kind: StateEvidenceKind,
    proposer: InitiatorReference | None,
    native_state: str | None,
) -> dict[str, object]:
    return {
        "run_id": run_id,
        "source_host": source_host,
        "source_sequence": source_sequence,
        "observed_monotonic_time_ns": observed_monotonic_time_ns,
        "clock_uncertainty_ns": clock_uncertainty_ns,
        "cause_record_ids": list(sorted(cause_record_ids)),
        "subject": {
            "subject_type": subject.subject_type.value,
            "observed_identity": subject.observed_identity,
            "canonical_identity": subject.canonical_identity,
        },
        "state_family": state_family.value,
        "previous_state": previous_state.value if previous_state is not None else None,
        "new_state": new_state.value,
        "evidence_kind": evidence_kind.value,
        "proposer": _initiator(proposer),
        "native_state": native_state,
    }


def _source_metadata(
    *,
    run_id: str,
    source_host: str,
    boot_id: str,
    clock_uncertainty_ns: int,
    controller: InitiatorReference,
    journal_payload: bytes,
    stream_payload: bytes,
    record_count: int,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": PRODUCTION_WORKFLOW_STATE_SOURCE_SCHEMA_V01,
            "run_id": run_id,
            "source_host": source_host,
            "boot_id": boot_id,
            "clock_domain_id": f"boot:{boot_id}",
            "clock_uncertainty_ns": clock_uncertainty_ns,
            "controller": _initiator(controller),
            "journal_artifact_id": f"production-workflow-state-journal:{run_id}",
            "journal_sha256": _sha256(journal_payload),
            "state_records_sha256": _sha256(stream_payload),
            "record_count": record_count,
        }
    )


def _expected_record_id(record: StateChangeRecord) -> str:
    envelope = record.envelope
    return canonical_record_id(
        schema_version=STATE_CHANGE_SCHEMA_V02,
        producer_version=PRODUCTION_WORKFLOW_STATE_PRODUCER_VERSION_V01,
        content=_record_content(
            run_id=envelope.run_id,
            source_host=envelope.source_host or "",
            source_sequence=envelope.source_sequence or 0,
            observed_monotonic_time_ns=envelope.observed_monotonic_time_ns or 0,
            clock_uncertainty_ns=envelope.clock_uncertainty_ns or 0,
            cause_record_ids=envelope.cause_record_ids,
            subject=record.subject,
            state_family=record.state_family,
            previous_state=record.previous_state,
            new_state=record.new_state,
            evidence_kind=record.evidence_kind,
            proposer=record.proposer,
            native_state=record.native_state,
        ),
        evidence=envelope.raw_evidence_references,
    )


def _fully_corroborated(records: tuple[StateChangeRecord, ...], clock: str) -> None:
    try:
        timeline = reconstruct_workflow_state(records, clock_domain_id=clock)
    except (TypeError, ValueError, WorkflowStateReconstructionError) as exc:
        raise ProductionWorkflowStateSourceError(
            "workflow-state source cannot be reconstructed"
        ) from exc
    if (
        not timeline.intervals
        or timeline.intervals[-1].stage
        not in {
            WorkflowStageV02.TERMINAL_SUCCESS,
            WorkflowStageV02.TERMINAL_FAILURE,
        }
        or timeline.intervals[0].stage is not WorkflowStageV02.PREPARE
        or timeline.intervals[0].disposition
        is not WorkflowStateEvidenceDisposition.PROPOSED_ONLY
        or any(
            item.disposition is not WorkflowStateEvidenceDisposition.CORROBORATED
            for item in timeline.intervals[1:]
        )
    ):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source is not fully corroborated"
        )


class ProductionWorkflowStateRecorder:
    """One non-resumable append-only recorder retained on interruption."""

    def __init__(
        self,
        configuration: ProductionWorkflowStateSourceConfiguration,
        monotonic_ns: Callable[[], int],
    ) -> None:
        self.configuration = configuration
        self._monotonic_ns = monotonic_ns
        self._partial = configuration.destination.with_name(
            f"{configuration.destination.name}.partial"
        )
        self._journal = self._partial / "workflow-state-journal.jsonl"
        self._records: list[StateChangeRecord] = []
        self._stage: WorkflowStageV02 | None = None
        self._last_time = -1
        self._sealed = False
        self.prepare_record = self.propose(WorkflowStageV02.PREPARE)

    def _next_time(self) -> int:
        value = self._monotonic_ns()
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            or value <= self._last_time
        ):
            raise ProductionWorkflowStateSourceError(
                "workflow-state monotonic clock did not advance"
            )
        self._last_time = value
        return value

    def _append(self, record: StateChangeRecord) -> StateChangeRecord:
        if self._sealed:
            raise ProductionWorkflowStateSourceError(
                "workflow-state recorder is already sealed"
            )
        payload = encode_canonical_record(record)
        descriptor = -1
        try:
            descriptor = os.open(
                self._journal,
                os.O_WRONLY
                | os.O_APPEND
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or stat.S_IMODE(before.st_mode) != 0o600
            ):
                raise OSError("unsafe")
            offset = 0
            while offset < len(payload):
                written = os.write(descriptor, payload[offset:])
                if written < 1:
                    raise OSError("short write")
                offset += written
            os.fsync(descriptor)
            after = os.fstat(descriptor)
            if (
                before.st_dev != after.st_dev
                or before.st_ino != after.st_ino
                or after.st_size != before.st_size + len(payload)
            ):
                raise OSError("journal changed")
        except OSError as exc:
            raise ProductionWorkflowStateSourceError(
                "workflow-state journal append failed"
            ) from exc
        finally:
            if descriptor >= 0:
                os.close(descriptor)
        self._records.append(record)
        return record

    def _record(
        self,
        *,
        subject: StateSubjectReference,
        state_family: StateFamily,
        previous_state: StateValue | None,
        new_state: StateValue,
        evidence_kind: StateEvidenceKind,
        proposer: InitiatorReference | None,
        native_state: str | None,
        evidence: tuple[RawEvidenceReference, ...],
        causes: tuple[StateChangeRecord, ...],
    ) -> StateChangeRecord:
        sequence = len(self._records) + 1
        observed = self._next_time()
        cause_ids = tuple(item.envelope.record_id for item in causes)
        available = {item.envelope.record_id for item in self._records}
        if any(value not in available for value in cause_ids):
            raise ProductionWorkflowStateSourceError(
                "workflow-state cause was not previously recorded"
            )
        content = _record_content(
            run_id=self.configuration.run_id,
            source_host=self.configuration.source_host,
            source_sequence=sequence,
            observed_monotonic_time_ns=observed,
            clock_uncertainty_ns=self.configuration.clock_uncertainty_ns,
            cause_record_ids=cause_ids,
            subject=subject,
            state_family=state_family,
            previous_state=previous_state,
            new_state=new_state,
            evidence_kind=evidence_kind,
            proposer=proposer,
            native_state=native_state,
        )
        record_id = canonical_record_id(
            schema_version=STATE_CHANGE_SCHEMA_V02,
            producer_version=PRODUCTION_WORKFLOW_STATE_PRODUCER_VERSION_V01,
            content=content,
            evidence=evidence,
        )
        return self._append(
            StateChangeRecord(
                envelope=CanonicalRecordEnvelope(
                    schema_version=STATE_CHANGE_SCHEMA_V02,
                    record_type=RecordType.STATE_CHANGE,
                    record_id=record_id,
                    run_id=self.configuration.run_id,
                    producer_id=PRODUCTION_WORKFLOW_STATE_PRODUCER_ID_V01,
                    producer_version=(
                        PRODUCTION_WORKFLOW_STATE_PRODUCER_VERSION_V01
                    ),
                    raw_evidence_references=evidence,
                    observed_monotonic_time_ns=observed,
                    source_host=self.configuration.source_host,
                    source_sequence=sequence,
                    clock_uncertainty_ns=self.configuration.clock_uncertainty_ns,
                    cause_record_ids=cause_ids,
                ),
                subject=subject,
                state_family=state_family,
                previous_state=previous_state,
                new_state=new_state,
                evidence_kind=evidence_kind,
                proposer=proposer,
                native_state=native_state,
            )
        )

    def observe(
        self,
        *,
        subject: StateSubjectReference,
        state_family: StateFamily,
        previous_state: StateValue | None,
        new_state: StateValue,
        native_state: str | None,
        evidence: tuple[RawEvidenceReference, ...],
    ) -> StateChangeRecord:
        """Record one independently evidenced platform or task transition."""

        if not evidence:
            raise ProductionWorkflowStateSourceError(
                "observed workflow support requires external evidence"
            )
        return self._record(
            subject=subject,
            state_family=state_family,
            previous_state=previous_state,
            new_state=new_state,
            evidence_kind=StateEvidenceKind.OBSERVED,
            proposer=None,
            native_state=native_state,
            evidence=evidence,
            causes=(),
        )

    def propose(
        self,
        stage: WorkflowStageV02,
        *,
        causes: tuple[StateChangeRecord, ...] = (),
    ) -> StateChangeRecord:
        """Append a controller proposal at the instant the controller advances."""

        if not isinstance(stage, WorkflowStageV02):
            raise ProductionWorkflowStateSourceError(
                "workflow-stage proposal is invalid"
            )
        sequence = len(self._records) + 1
        evidence = (
            RawEvidenceReference(
                self.configuration.journal_artifact_id,
                f"line:{sequence}",
            ),
        )
        record = self._record(
            subject=StateSubjectReference(
                subject_type=StateSubjectType.RUN,
                observed_identity=self.configuration.run_id,
                canonical_identity=f"run:{self.configuration.run_id}",
            ),
            state_family=StateFamily.WORKFLOW,
            previous_state=self._stage,
            new_state=stage,
            evidence_kind=StateEvidenceKind.PROPOSED,
            proposer=self.configuration.controller,
            native_state=None,
            evidence=evidence,
            causes=causes,
        )
        self._stage = stage
        return record

    def seal(self) -> ProductionWorkflowStateSource:
        """Seal only a terminal, fully corroborated source and replay it."""

        if self._sealed:
            raise ProductionWorkflowStateSourceError(
                "workflow-state recorder is already sealed"
            )
        records = tuple(self._records)
        _fully_corroborated(records, self.configuration.clock_domain_id)
        stream_path = self._partial / "state-records.jsonl"
        write_canonical_record_stream(
            stream_path,
            records,
            expected_run_id=self.configuration.run_id,
        )
        journal_payload = _regular_bytes(
            self._journal, "workflow-state journal"
        )
        stream_payload = _regular_bytes(stream_path, "state-record stream")
        metadata = _source_metadata(
            run_id=self.configuration.run_id,
            source_host=self.configuration.source_host,
            boot_id=self.configuration.boot_id,
            clock_uncertainty_ns=self.configuration.clock_uncertainty_ns,
            controller=self.configuration.controller,
            journal_payload=journal_payload,
            stream_payload=stream_payload,
            record_count=len(records),
        )
        _write_once(self._partial / "workflow-state-source.json", metadata)
        payloads = {
            name: _regular_bytes(self._partial / name, name)
            for name in _PAYLOAD_FILES
        }
        _write_once(self._partial / "SHA256SUMS", _manifest(payloads))
        directory = os.open(self._partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        verify_production_workflow_state_source(self._partial)
        if (
            self.configuration.destination.exists()
            or self.configuration.destination.is_symlink()
        ):
            raise FileExistsError(self.configuration.destination)
        os.rename(self._partial, self.configuration.destination)
        parent = os.open(
            self.configuration.destination.parent, os.O_RDONLY | os.O_DIRECTORY
        )
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
        self._sealed = True
        return ProductionWorkflowStateSource(
            directory=self.configuration.destination,
            run_id=self.configuration.run_id,
            source_host=self.configuration.source_host,
            clock_domain_id=self.configuration.clock_domain_id,
            controller=self.configuration.controller,
            records=records,
        )


def begin_production_workflow_state_source(
    configuration: ProductionWorkflowStateSourceConfiguration,
    *,
    monotonic_ns: Callable[[], int] = time.monotonic_ns,
) -> ProductionWorkflowStateRecorder:
    """Create a unique retained staging source and record `prepare`."""

    if not isinstance(configuration, ProductionWorkflowStateSourceConfiguration):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source configuration is invalid"
        )
    if not callable(monotonic_ns):
        raise ProductionWorkflowStateSourceError(
            "workflow-state monotonic clock is invalid"
        )
    output = configuration.destination
    partial = output.with_name(f"{output.name}.partial")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    try:
        parent = output.parent.lstat()
        if stat.S_ISLNK(parent.st_mode) or not stat.S_ISDIR(parent.st_mode):
            raise OSError("unsafe")
        partial.mkdir(mode=0o700)
        _write_once(partial / "workflow-state-journal.jsonl", b"")
    except ProductionWorkflowStateSourceError:
        raise
    except OSError as exc:
        raise ProductionWorkflowStateSourceError(
            "workflow-state staging directory cannot be created"
        ) from exc
    return ProductionWorkflowStateRecorder(configuration, monotonic_ns)


def _metadata(payload: bytes) -> dict[str, object]:
    expected = {
        "schema_version",
        "run_id",
        "source_host",
        "boot_id",
        "clock_domain_id",
        "clock_uncertainty_ns",
        "controller",
        "journal_artifact_id",
        "journal_sha256",
        "state_records_sha256",
        "record_count",
    }
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionWorkflowStateSourceError(
            "workflow-state source metadata is invalid"
        ) from exc
    if (
        not isinstance(value, dict)
        or set(value) != expected
        or _canonical_json(value) != payload
        or value["schema_version"] != PRODUCTION_WORKFLOW_STATE_SOURCE_SCHEMA_V01
    ):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source metadata is invalid"
        )
    return value


def verify_production_workflow_state_source(
    directory: Path,
) -> ProductionWorkflowStateSource:
    """Independently replay one sealed or pre-publication source package."""

    root = Path(directory)
    try:
        metadata = root.lstat()
        names = {path.name for path in root.iterdir()}
    except OSError as exc:
        raise ProductionWorkflowStateSourceError(
            "workflow-state source directory is unavailable"
        ) from exc
    if (
        not root.is_absolute()
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or names != _FILES
    ):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source directory is incomplete or unsafe"
        )
    payloads = {
        name: _regular_bytes(root / name, name) for name in _PAYLOAD_FILES
    }
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source manifest disagrees"
        )
    values = _metadata(payloads["workflow-state-source.json"])
    run_id = values["run_id"]
    source_host = values["source_host"]
    boot_id = values["boot_id"]
    clock_domain_id = values["clock_domain_id"]
    count = values["record_count"]
    uncertainty = values["clock_uncertainty_ns"]
    if (
        not isinstance(run_id, str)
        or _RUN_ID.fullmatch(run_id) is None
        or not isinstance(source_host, str)
        or not source_host.strip()
        or not isinstance(boot_id, str)
        or _BOOT_ID.fullmatch(boot_id) is None
        or clock_domain_id != f"boot:{boot_id}"
        or isinstance(count, bool)
        or not isinstance(count, int)
        or count < 1
        or isinstance(uncertainty, bool)
        or not isinstance(uncertainty, int)
        or uncertainty < 0
        or values["journal_artifact_id"]
        != f"production-workflow-state-journal:{run_id}"
        or values["journal_sha256"]
        != _sha256(payloads["workflow-state-journal.jsonl"])
        or values["state_records_sha256"]
        != _sha256(payloads["state-records.jsonl"])
    ):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source identities disagree"
        )
    journal: list[StateChangeRecord] = []
    try:
        for sequence, line in enumerate(
            payloads["workflow-state-journal.jsonl"].splitlines(keepends=True),
            start=1,
        ):
            record = decode_canonical_record_line(line)
            if (
                not isinstance(record, StateChangeRecord)
                or encode_canonical_record(record) != line
                or record.envelope.schema_version != STATE_CHANGE_SCHEMA_V02
                or record.envelope.producer_id
                != PRODUCTION_WORKFLOW_STATE_PRODUCER_ID_V01
                or record.envelope.producer_version
                != PRODUCTION_WORKFLOW_STATE_PRODUCER_VERSION_V01
                or record.envelope.run_id != run_id
                or record.envelope.source_host != source_host
                or record.envelope.source_sequence != sequence
                or record.envelope.clock_uncertainty_ns != uncertainty
                or record.envelope.observed_monotonic_time_ns is None
                or record.envelope.record_id != _expected_record_id(record)
                or (
                    journal
                    and record.envelope.observed_monotonic_time_ns
                    <= journal[-1].envelope.observed_monotonic_time_ns
                )
            ):
                raise ValueError("journal record")
            if record.evidence_kind is StateEvidenceKind.PROPOSED and (
                record.envelope.raw_evidence_references
                != (
                    RawEvidenceReference(
                        f"production-workflow-state-journal:{run_id}",
                        f"line:{sequence}",
                    ),
                )
            ):
                raise ValueError("proposal evidence")
            if record.evidence_kind is StateEvidenceKind.OBSERVED and any(
                item.artifact_id
                == f"production-workflow-state-journal:{run_id}"
                for item in record.envelope.raw_evidence_references
            ):
                raise ValueError("observation self-reference")
            journal.append(record)
    except (TypeError, ValueError) as exc:
        raise ProductionWorkflowStateSourceError(
            "workflow-state journal replay failed"
        ) from exc
    records = tuple(journal)
    if len(records) != count:
        raise ProductionWorkflowStateSourceError(
            "workflow-state source record count disagrees"
        )
    expected_stream = b"".join(
        encode_canonical_record(record)
        for record in sorted(records, key=lambda item: item.envelope.record_id)
    )
    if payloads["state-records.jsonl"] != expected_stream:
        raise ProductionWorkflowStateSourceError(
            "workflow-state canonical stream disagrees with journal"
        )
    controller = records[0].proposer
    if (
        controller is None
        or any(
            record.proposer != controller
            for record in records
            if record.evidence_kind is StateEvidenceKind.PROPOSED
        )
        or payloads["workflow-state-source.json"]
        != _source_metadata(
            run_id=run_id,
            source_host=source_host,
            boot_id=boot_id,
            clock_uncertainty_ns=uncertainty,
            controller=controller,
            journal_payload=payloads["workflow-state-journal.jsonl"],
            stream_payload=payloads["state-records.jsonl"],
            record_count=len(records),
        )
    ):
        raise ProductionWorkflowStateSourceError(
            "workflow-state source metadata disagrees with journal"
        )
    _fully_corroborated(records, str(clock_domain_id))
    return ProductionWorkflowStateSource(
        directory=root,
        run_id=run_id,
        source_host=source_host,
        clock_domain_id=str(clock_domain_id),
        controller=controller,
        records=records,
    )
