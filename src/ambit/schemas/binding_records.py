"""Immutable runtime-binding claims and evidence-based assessments."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .canonical_records import CanonicalRecordEnvelope, RecordType
from .operation_records import InitiatorReference, ResourceReference, ResourceType
from .run_artifacts import VersionedReference


BINDING_SCHEMA_V01 = "ambit.binding/v0.1"
_RECORD_ID_RE = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class BindingRecordValidationError(ValueError):
    """Raised when a binding record or binding chain is invalid."""


class BindingStatus(str, enum.Enum):
    CLAIMED = "claimed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    UNRESOLVED = "unresolved"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise BindingRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_record_id(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _RECORD_ID_RE.fullmatch(value):
        raise BindingRecordValidationError(
            f"{field_name} must be a canonical record-sha256 identity"
        )


def _validate_record_ids(field_name: str, values: tuple[str, ...]) -> None:
    for value in values:
        _require_record_id(field_name, value)
    if len(values) != len(set(values)):
        raise BindingRecordValidationError(f"{field_name} values must be unique")


@dataclass(frozen=True)
class BindingRecord:
    """One immutable claim or assessment for a dynamic runtime binding."""

    envelope: CanonicalRecordEnvelope
    binding_key: str
    resource: ResourceReference
    status: BindingStatus
    claimant: InitiatorReference | None
    confirmation_rule: VersionedReference | None
    supporting_record_ids: tuple[str, ...]
    conflicting_record_ids: tuple[str, ...]
    supersedes_record_id: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise BindingRecordValidationError(
                "envelope must be a CanonicalRecordEnvelope"
            )
        if self.envelope.record_type is not RecordType.BINDING:
            raise BindingRecordValidationError(
                "envelope record_type must be binding"
            )
        if self.envelope.schema_version != BINDING_SCHEMA_V01:
            raise BindingRecordValidationError(
                f"envelope schema_version must be {BINDING_SCHEMA_V01}"
            )
        _require_text("binding_key", self.binding_key)
        if not isinstance(self.resource, ResourceReference):
            raise BindingRecordValidationError(
                "resource must be a ResourceReference"
            )
        if self.resource.resource_type is not ResourceType.SLURM_JOB:
            raise BindingRecordValidationError(
                "binding schema v0.1 supports only Slurm job resources"
            )
        if not isinstance(self.status, BindingStatus):
            raise BindingRecordValidationError(
                "status must be a supported BindingStatus"
            )
        if self.claimant is not None and not isinstance(
            self.claimant, InitiatorReference
        ):
            raise BindingRecordValidationError(
                "claimant must be an InitiatorReference or null"
            )
        if self.confirmation_rule is not None and not isinstance(
            self.confirmation_rule, VersionedReference
        ):
            raise BindingRecordValidationError(
                "confirmation_rule must be a VersionedReference or null"
            )

        _validate_record_ids("supporting_record_ids", self.supporting_record_ids)
        _validate_record_ids("conflicting_record_ids", self.conflicting_record_ids)
        overlap = set(self.supporting_record_ids) & set(
            self.conflicting_record_ids
        )
        if overlap:
            raise BindingRecordValidationError(
                "a record cannot be both supporting and conflicting evidence"
            )
        if self.supersedes_record_id is not None:
            _require_record_id(
                "supersedes_record_id", self.supersedes_record_id
            )

        linked_evidence = set(self.supporting_record_ids) | set(
            self.conflicting_record_ids
        )
        forbidden_evidence = {self.envelope.record_id}
        if self.supersedes_record_id is not None:
            forbidden_evidence.add(self.supersedes_record_id)
        if linked_evidence & forbidden_evidence:
            raise BindingRecordValidationError(
                "assessment evidence must be independent of self and superseded claim"
            )

        if self.status is BindingStatus.CLAIMED:
            self._validate_claim()
        else:
            self._validate_assessment()

        object.__setattr__(
            self, "supporting_record_ids", tuple(sorted(self.supporting_record_ids))
        )
        object.__setattr__(
            self, "conflicting_record_ids", tuple(sorted(self.conflicting_record_ids))
        )

    def _validate_claim(self) -> None:
        if self.claimant is None:
            raise BindingRecordValidationError("claimed binding requires claimant")
        if self.confirmation_rule is not None:
            raise BindingRecordValidationError(
                "claimed binding forbids confirmation_rule"
            )
        if self.supporting_record_ids:
            raise BindingRecordValidationError(
                "claimed binding forbids supporting_record_ids"
            )
        if self.conflicting_record_ids:
            raise BindingRecordValidationError(
                "claimed binding forbids conflicting_record_ids"
            )
        if self.supersedes_record_id is not None:
            raise BindingRecordValidationError(
                "claimed binding forbids supersedes_record_id"
            )

    def _validate_assessment(self) -> None:
        if self.claimant is not None:
            raise BindingRecordValidationError(
                "assessment binding forbids claimant"
            )
        if self.confirmation_rule is None:
            raise BindingRecordValidationError(
                "assessment binding requires confirmation_rule"
            )
        if self.supersedes_record_id is None:
            raise BindingRecordValidationError(
                "assessment binding requires supersedes_record_id"
            )

        if self.status is BindingStatus.CONFIRMED:
            if not self.supporting_record_ids:
                raise BindingRecordValidationError(
                    "confirmed binding requires supporting_record_ids"
                )
            if self.conflicting_record_ids:
                raise BindingRecordValidationError(
                    "confirmed binding forbids conflicting_record_ids"
                )
            if self.resource.canonical_identity is None:
                raise BindingRecordValidationError(
                    "confirmed binding requires resource canonical_identity"
                )
        elif self.status is BindingStatus.REJECTED:
            if not self.conflicting_record_ids:
                raise BindingRecordValidationError(
                    "rejected binding requires conflicting_record_ids"
                )
            if self.supporting_record_ids:
                raise BindingRecordValidationError(
                    "rejected binding forbids supporting_record_ids"
                )


def resolve_terminal_binding(
    records: tuple[BindingRecord, ...],
) -> BindingRecord:
    """Return the explicit terminal record of one unambiguous binding chain."""

    if not records:
        raise BindingRecordValidationError("binding chain cannot be empty")
    if not all(isinstance(record, BindingRecord) for record in records):
        raise BindingRecordValidationError(
            "binding chain entries must be BindingRecord values"
        )

    by_id = {record.envelope.record_id: record for record in records}
    if len(by_id) != len(records):
        raise BindingRecordValidationError(
            "binding chain record_id values must be unique"
        )
    claims = [record for record in records if record.status is BindingStatus.CLAIMED]
    if len(claims) != 1:
        raise BindingRecordValidationError(
            "binding chain must contain exactly one claim root"
        )
    root = claims[0]

    canonical_identities = set()
    for record in records:
        if record.envelope.run_id != root.envelope.run_id:
            raise BindingRecordValidationError(
                "binding chain cannot change run_id"
            )
        if record.binding_key != root.binding_key:
            raise BindingRecordValidationError(
                "binding chain cannot change binding_key"
            )
        if (
            record.resource.resource_type is not root.resource.resource_type
            or record.resource.observed_identity
            != root.resource.observed_identity
        ):
            raise BindingRecordValidationError(
                "binding chain cannot change resource identity"
            )
        if record.resource.canonical_identity is not None:
            canonical_identities.add(record.resource.canonical_identity)
    if len(canonical_identities) > 1:
        raise BindingRecordValidationError(
            "binding chain cannot change resource canonical_identity"
        )

    child_by_parent: dict[str, BindingRecord] = {}
    for record in records:
        parent_id = record.supersedes_record_id
        if parent_id is None:
            continue
        if parent_id not in by_id:
            raise BindingRecordValidationError(
                "binding chain references a missing superseded record"
            )
        if parent_id in child_by_parent:
            raise BindingRecordValidationError(
                "binding chain contains an ambiguous branch"
            )
        child_by_parent[parent_id] = record

    current = root
    visited = {root.envelope.record_id}
    while current.envelope.record_id in child_by_parent:
        current = child_by_parent[current.envelope.record_id]
        current_id = current.envelope.record_id
        if current_id in visited:
            raise BindingRecordValidationError("binding chain contains a cycle")
        visited.add(current_id)

    if len(visited) != len(records):
        raise BindingRecordValidationError(
            "binding records do not form one connected supersession chain"
        )
    return current
