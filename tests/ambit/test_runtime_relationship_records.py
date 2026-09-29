from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.runtime_relationship_records import (
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
    RuntimeRelationshipRecordValidationError,
)


RECORD_ID = "record-sha256:" + "e" * 64
RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"


def envelope(
    *,
    record_type: RecordType = RecordType.RUNTIME_RELATIONSHIP,
    schema_version: str = "ambit.runtime-relationship/v0.1",
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=RECORD_ID,
        run_id=RUN_ID,
        producer_id="runtime-relationship-normalizer",
        producer_version="0.1",
        raw_evidence_references=(
            RawEvidenceReference("slurm-runtime", "record:4182"),
        ),
    )


def entity(entity_type: RuntimeEntityType) -> RuntimeEntityReference:
    identities = {
        RuntimeEntityType.SLURM_JOB: (
            "job:4182",
            "slurm-job:pilot-cluster:4182",
        ),
        RuntimeEntityType.COMPUTE_NODE: (
            "pilot-cn01",
            "compute-node:pilot-cluster:pilot-cn01",
        ),
        RuntimeEntityType.CONTAINER: (
            "instance:K1",
            "container:pilot-cluster:4182:K1",
        ),
        RuntimeEntityType.PROCESS: (
            "pid:1260",
            "process:pilot-cluster:4182:1260",
        ),
    }
    observed, canonical = identities[entity_type]
    return RuntimeEntityReference(entity_type, observed, canonical)


def relationship_record(**changes: object) -> RuntimeRelationshipRecord:
    values = {
        "envelope": envelope(),
        "subject": entity(RuntimeEntityType.SLURM_JOB),
        "relationship": RuntimeRelationship.SCHEDULED_ON,
        "object": entity(RuntimeEntityType.COMPUTE_NODE),
    }
    values.update(changes)
    return RuntimeRelationshipRecord(**values)


@pytest.mark.parametrize(
    ("subject_type", "relationship", "object_type"),
    [
        (
            RuntimeEntityType.SLURM_JOB,
            RuntimeRelationship.SCHEDULED_ON,
            RuntimeEntityType.COMPUTE_NODE,
        ),
        (
            RuntimeEntityType.SLURM_JOB,
            RuntimeRelationship.LAUNCHED,
            RuntimeEntityType.CONTAINER,
        ),
        (
            RuntimeEntityType.SLURM_JOB,
            RuntimeRelationship.LAUNCHED,
            RuntimeEntityType.PROCESS,
        ),
        (
            RuntimeEntityType.CONTAINER,
            RuntimeRelationship.LAUNCHED,
            RuntimeEntityType.PROCESS,
        ),
    ],
)
def test_v01_represents_only_the_four_pilot_runtime_relationships(
    subject_type: RuntimeEntityType,
    relationship: RuntimeRelationship,
    object_type: RuntimeEntityType,
) -> None:
    value = relationship_record(
        subject=entity(subject_type),
        relationship=relationship,
        object=entity(object_type),
    )

    assert value.subject.entity_type is subject_type
    assert value.relationship is relationship
    assert value.object.entity_type is object_type


@pytest.mark.parametrize(
    ("subject_type", "relationship", "object_type"),
    [
        (
            RuntimeEntityType.COMPUTE_NODE,
            RuntimeRelationship.SCHEDULED_ON,
            RuntimeEntityType.SLURM_JOB,
        ),
        (
            RuntimeEntityType.CONTAINER,
            RuntimeRelationship.SCHEDULED_ON,
            RuntimeEntityType.COMPUTE_NODE,
        ),
        (
            RuntimeEntityType.PROCESS,
            RuntimeRelationship.LAUNCHED,
            RuntimeEntityType.CONTAINER,
        ),
    ],
)
def test_v01_rejects_unapproved_endpoint_combinations(
    subject_type: RuntimeEntityType,
    relationship: RuntimeRelationship,
    object_type: RuntimeEntityType,
) -> None:
    with pytest.raises(RuntimeRelationshipRecordValidationError, match="not valid"):
        relationship_record(
            subject=entity(subject_type),
            relationship=relationship,
            object=entity(object_type),
        )


def test_record_requires_runtime_relationship_envelope() -> None:
    with pytest.raises(RuntimeRelationshipRecordValidationError, match="record_type"):
        relationship_record(
            envelope=envelope(record_type=RecordType.STATE_CHANGE)
        )


def test_record_requires_v01_schema() -> None:
    with pytest.raises(RuntimeRelationshipRecordValidationError, match="schema_version"):
        relationship_record(
            envelope=envelope(schema_version="ambit.state-change/v0.1")
        )


@pytest.mark.parametrize("field", ["observed_identity", "canonical_identity"])
def test_entity_rejects_blank_identity_when_present(field: str) -> None:
    values = {
        "entity_type": RuntimeEntityType.PROCESS,
        "observed_identity": "pid:1260",
        "canonical_identity": "process:pilot-cluster:4182:1260",
    }
    values[field] = " "

    with pytest.raises(RuntimeRelationshipRecordValidationError, match=field):
        RuntimeEntityReference(**values)


def test_observation_may_precede_canonical_identity_resolution() -> None:
    value = RuntimeEntityReference(
        RuntimeEntityType.PROCESS,
        "pid:1260",
        None,
    )

    assert value.canonical_identity is None


def test_record_is_evidence_not_a_certainty_or_contract_decision() -> None:
    value = relationship_record()

    assert not hasattr(value, "certainty")
    assert not hasattr(value, "status")
    assert not hasattr(value, "contract_decision")


def test_record_is_immutable() -> None:
    value = relationship_record()

    with pytest.raises(FrozenInstanceError):
        value.relationship = RuntimeRelationship.LAUNCHED  # type: ignore[misc]
