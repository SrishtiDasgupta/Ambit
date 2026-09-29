"""Observed runtime relationships used by the deterministic HPC pilot."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .canonical_records import CanonicalRecordEnvelope, RecordType


RUNTIME_RELATIONSHIP_SCHEMA_V01 = "ambit.runtime-relationship/v0.1"


class RuntimeRelationshipRecordValidationError(ValueError):
    """Raised when an observed runtime relationship is invalid."""


class RuntimeEntityType(str, enum.Enum):
    SLURM_JOB = "slurm-job"
    COMPUTE_NODE = "compute-node"
    CONTAINER = "container"
    PROCESS = "process"


class RuntimeRelationship(str, enum.Enum):
    SCHEDULED_ON = "scheduled-on"
    LAUNCHED = "launched"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeRelationshipRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_optional_text(field_name: str, value: str | None) -> None:
    if value is not None:
        _require_text(field_name, value)


@dataclass(frozen=True)
class RuntimeEntityReference:
    """Observed and, when resolved, canonical identity of one runtime entity."""

    entity_type: RuntimeEntityType
    observed_identity: str
    canonical_identity: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.entity_type, RuntimeEntityType):
            raise RuntimeRelationshipRecordValidationError(
                "entity_type must be a supported RuntimeEntityType"
            )
        _require_text("observed_identity", self.observed_identity)
        _require_optional_text("canonical_identity", self.canonical_identity)


_ALLOWED_ENDPOINTS = {
    RuntimeRelationship.SCHEDULED_ON: {
        (RuntimeEntityType.SLURM_JOB, RuntimeEntityType.COMPUTE_NODE),
    },
    RuntimeRelationship.LAUNCHED: {
        (RuntimeEntityType.SLURM_JOB, RuntimeEntityType.CONTAINER),
        (RuntimeEntityType.SLURM_JOB, RuntimeEntityType.PROCESS),
        (RuntimeEntityType.CONTAINER, RuntimeEntityType.PROCESS),
    },
}


@dataclass(frozen=True)
class RuntimeRelationshipRecord:
    """One normalized platform observation, without inferred certainty."""

    envelope: CanonicalRecordEnvelope
    subject: RuntimeEntityReference
    relationship: RuntimeRelationship
    object: RuntimeEntityReference

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise RuntimeRelationshipRecordValidationError(
                "envelope must be a CanonicalRecordEnvelope"
            )
        if self.envelope.record_type is not RecordType.RUNTIME_RELATIONSHIP:
            raise RuntimeRelationshipRecordValidationError(
                "envelope record_type must be runtime-relationship"
            )
        if self.envelope.schema_version != RUNTIME_RELATIONSHIP_SCHEMA_V01:
            raise RuntimeRelationshipRecordValidationError(
                "envelope schema_version must be "
                f"{RUNTIME_RELATIONSHIP_SCHEMA_V01}"
            )
        if not isinstance(self.subject, RuntimeEntityReference):
            raise RuntimeRelationshipRecordValidationError(
                "subject must be a RuntimeEntityReference"
            )
        if not isinstance(self.relationship, RuntimeRelationship):
            raise RuntimeRelationshipRecordValidationError(
                "relationship must be a supported RuntimeRelationship"
            )
        if not isinstance(self.object, RuntimeEntityReference):
            raise RuntimeRelationshipRecordValidationError(
                "object must be a RuntimeEntityReference"
            )

        endpoints = (self.subject.entity_type, self.object.entity_type)
        if endpoints not in _ALLOWED_ENDPOINTS[self.relationship]:
            raise RuntimeRelationshipRecordValidationError(
                f"{self.relationship.value} is not valid for "
                f"{self.subject.entity_type.value}->{self.object.entity_type.value}"
            )
