from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.binding_records import (
    BindingRecord,
    BindingRecordValidationError,
    BindingStatus,
    resolve_terminal_binding,
)
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import (
    InitiatorReference,
    InitiatorType,
    ResourceReference,
    ResourceType,
)
from src.ambit.schemas.run_artifacts import VersionedReference


CLAIM_ID = "record-sha256:" + "a" * 64
ASSESSMENT_ID = "record-sha256:" + "b" * 64
SUPPORT_ID = "record-sha256:" + "c" * 64
CONFLICT_ID = "record-sha256:" + "d" * 64


def envelope(
    *,
    record_id: str = CLAIM_ID,
    record_type: RecordType = RecordType.BINDING,
    schema_version: str = "ambit.binding/v0.1",
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=record_id,
        run_id="6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92",
        producer_id="binding-normalizer",
        producer_version="0.1",
        raw_evidence_references=(
            RawEvidenceReference("controller", "line:1"),
        ),
    )


def controller() -> InitiatorReference:
    return InitiatorReference(
        initiator_type=InitiatorType.CONTROLLER,
        observed_identity="pid:901",
        canonical_identity="controller:C1",
    )


def slurm_job(*, canonical: str | None = "slurm-job:cluster-a:4182") -> ResourceReference:
    return ResourceReference(
        resource_type=ResourceType.SLURM_JOB,
        observed_identity="job:4182",
        canonical_identity=canonical,
    )


def rule() -> VersionedReference:
    return VersionedReference(
        identifier="slurm-job-binding-confirmation",
        version="0.1",
    )


def claimed_binding(**changes: object) -> BindingRecord:
    values = {
        "envelope": envelope(),
        "binding_key": "worker_job",
        "resource": slurm_job(canonical=None),
        "status": BindingStatus.CLAIMED,
        "claimant": controller(),
        "confirmation_rule": None,
        "supporting_record_ids": (),
        "conflicting_record_ids": (),
        "supersedes_record_id": None,
    }
    values.update(changes)
    return BindingRecord(**values)


def assessed_binding(status: BindingStatus, **changes: object) -> BindingRecord:
    values = {
        "envelope": envelope(record_id=ASSESSMENT_ID),
        "binding_key": "worker_job",
        "resource": slurm_job(),
        "status": status,
        "claimant": None,
        "confirmation_rule": rule(),
        "supporting_record_ids": (),
        "conflicting_record_ids": (),
        "supersedes_record_id": CLAIM_ID,
    }
    values.update(changes)
    return BindingRecord(**values)


def test_claim_records_controller_statement_without_treating_it_as_confirmation() -> None:
    value = claimed_binding()

    assert value.status is BindingStatus.CLAIMED
    assert value.resource.canonical_identity is None
    assert value.confirmation_rule is None


def test_binding_record_requires_binding_envelope() -> None:
    with pytest.raises(BindingRecordValidationError, match="record_type"):
        claimed_binding(envelope=envelope(record_type=RecordType.OPERATION))


def test_binding_record_requires_v01_binding_schema() -> None:
    with pytest.raises(BindingRecordValidationError, match="schema_version"):
        claimed_binding(envelope=envelope(schema_version="ambit.operation/v0.1"))


def test_binding_key_must_not_be_blank() -> None:
    with pytest.raises(BindingRecordValidationError, match="binding_key"):
        claimed_binding(binding_key=" ")


def test_v01_supports_only_slurm_job_bindings() -> None:
    file_resource = ResourceReference(
        resource_type=ResourceType.FILE,
        observed_identity="/tmp/result.json",
    )
    with pytest.raises(BindingRecordValidationError, match="Slurm job"):
        claimed_binding(resource=file_resource)


def test_claim_requires_claimant() -> None:
    with pytest.raises(BindingRecordValidationError, match="claimant"):
        claimed_binding(claimant=None)


@pytest.mark.parametrize(
    "field",
    [
        "confirmation_rule",
        "supporting_record_ids",
        "conflicting_record_ids",
        "supersedes_record_id",
    ],
)
def test_claim_forbids_assessment_fields(field: str) -> None:
    invalid_values = {
        "confirmation_rule": rule(),
        "supporting_record_ids": (SUPPORT_ID,),
        "conflicting_record_ids": (CONFLICT_ID,),
        "supersedes_record_id": SUPPORT_ID,
    }
    with pytest.raises(BindingRecordValidationError, match=field):
        claimed_binding(**{field: invalid_values[field]})


@pytest.mark.parametrize(
    "status",
    [BindingStatus.CONFIRMED, BindingStatus.REJECTED, BindingStatus.UNRESOLVED],
)
def test_assessment_requires_explicit_supersession(status: BindingStatus) -> None:
    with pytest.raises(BindingRecordValidationError, match="supersedes_record_id"):
        assessed_binding(status, supersedes_record_id=None)


@pytest.mark.parametrize(
    "status",
    [BindingStatus.CONFIRMED, BindingStatus.REJECTED, BindingStatus.UNRESOLVED],
)
def test_assessment_requires_versioned_confirmation_rule(status: BindingStatus) -> None:
    with pytest.raises(BindingRecordValidationError, match="confirmation_rule"):
        assessed_binding(status, confirmation_rule=None)


def test_assessment_forbids_repeated_claimant() -> None:
    with pytest.raises(BindingRecordValidationError, match="claimant"):
        assessed_binding(BindingStatus.UNRESOLVED, claimant=controller())


def test_confirmed_binding_requires_independent_support() -> None:
    with pytest.raises(BindingRecordValidationError, match="supporting"):
        assessed_binding(BindingStatus.CONFIRMED)


def test_confirmed_binding_requires_canonical_runtime_identity() -> None:
    with pytest.raises(BindingRecordValidationError, match="canonical_identity"):
        assessed_binding(
            BindingStatus.CONFIRMED,
            resource=slurm_job(canonical=None),
            supporting_record_ids=(SUPPORT_ID,),
        )


def test_confirmed_binding_accepts_independent_support() -> None:
    value = assessed_binding(
        BindingStatus.CONFIRMED,
        supporting_record_ids=(SUPPORT_ID,),
    )

    assert value.supporting_record_ids == (SUPPORT_ID,)


def test_confirmed_binding_forbids_conflicting_evidence() -> None:
    with pytest.raises(BindingRecordValidationError, match="conflicting"):
        assessed_binding(
            BindingStatus.CONFIRMED,
            supporting_record_ids=(SUPPORT_ID,),
            conflicting_record_ids=(CONFLICT_ID,),
        )


def test_rejected_binding_requires_conflicting_evidence() -> None:
    with pytest.raises(BindingRecordValidationError, match="conflicting"):
        assessed_binding(BindingStatus.REJECTED)


def test_rejected_binding_forbids_supporting_evidence() -> None:
    with pytest.raises(BindingRecordValidationError, match="supporting"):
        assessed_binding(
            BindingStatus.REJECTED,
            supporting_record_ids=(SUPPORT_ID,),
            conflicting_record_ids=(CONFLICT_ID,),
        )


@pytest.mark.parametrize(
    ("supporting", "conflicting"),
    [
        ((), ()),
        ((SUPPORT_ID,), ()),
        ((), (CONFLICT_ID,)),
        ((SUPPORT_ID,), (CONFLICT_ID,)),
    ],
)
def test_unresolved_represents_insufficient_or_contradictory_evidence(
    supporting: tuple[str, ...], conflicting: tuple[str, ...]
) -> None:
    value = assessed_binding(
        BindingStatus.UNRESOLVED,
        supporting_record_ids=supporting,
        conflicting_record_ids=conflicting,
    )

    assert value.status is BindingStatus.UNRESOLVED


def test_supporting_and_conflicting_records_cannot_overlap() -> None:
    with pytest.raises(BindingRecordValidationError, match="both supporting and conflicting"):
        assessed_binding(
            BindingStatus.UNRESOLVED,
            supporting_record_ids=(SUPPORT_ID,),
            conflicting_record_ids=(SUPPORT_ID,),
        )


@pytest.mark.parametrize("field", ["supporting_record_ids", "conflicting_record_ids"])
def test_evidence_record_ids_must_be_unique(field: str) -> None:
    with pytest.raises(BindingRecordValidationError, match="unique"):
        assessed_binding(
            BindingStatus.UNRESOLVED,
            **{field: (SUPPORT_ID, SUPPORT_ID)},
        )


@pytest.mark.parametrize(
    ("field", "record_id"),
    [
        ("supporting_record_ids", ASSESSMENT_ID),
        ("conflicting_record_ids", ASSESSMENT_ID),
        ("supporting_record_ids", CLAIM_ID),
        ("conflicting_record_ids", CLAIM_ID),
    ],
)
def test_assessment_evidence_must_be_independent_of_self_and_claim(
    field: str, record_id: str
) -> None:
    with pytest.raises(BindingRecordValidationError, match="independent"):
        assessed_binding(
            BindingStatus.UNRESOLVED,
            **{field: (record_id,)},
        )


@pytest.mark.parametrize(
    "field",
    ["supporting_record_ids", "conflicting_record_ids", "supersedes_record_id"],
)
def test_linked_records_require_canonical_record_identity(field: str) -> None:
    invalid_value: object = ("record-17",) if field.endswith("_ids") else "record-17"
    with pytest.raises(BindingRecordValidationError, match=field):
        assessed_binding(BindingStatus.UNRESOLVED, **{field: invalid_value})


def test_binding_record_is_immutable() -> None:
    value = claimed_binding()
    with pytest.raises(FrozenInstanceError):
        value.status = BindingStatus.CONFIRMED  # type: ignore[misc]


def test_binding_record_does_not_contain_contract_classification() -> None:
    value = claimed_binding()

    assert not hasattr(value, "decision")
    assert not hasattr(value, "matched_rule")
    assert not hasattr(value, "permitted")


def test_terminal_binding_is_resolved_from_links_not_input_order() -> None:
    claim = claimed_binding()
    terminal = assessed_binding(
        BindingStatus.CONFIRMED,
        supporting_record_ids=(SUPPORT_ID,),
    )

    assert resolve_terminal_binding((terminal, claim)) is terminal


def test_claim_is_terminal_until_an_assessment_exists() -> None:
    claim = claimed_binding()

    assert resolve_terminal_binding((claim,)) is claim


def test_linear_assessment_history_has_one_terminal_record() -> None:
    claim = claimed_binding()
    unresolved = assessed_binding(BindingStatus.UNRESOLVED)
    confirmed = assessed_binding(
        BindingStatus.CONFIRMED,
        envelope=envelope(record_id="record-sha256:" + "e" * 64),
        supersedes_record_id=ASSESSMENT_ID,
        supporting_record_ids=(SUPPORT_ID,),
    )

    assert resolve_terminal_binding((confirmed, claim, unresolved)) is confirmed


def test_branching_assessments_are_ambiguous() -> None:
    claim = claimed_binding()
    unresolved = assessed_binding(BindingStatus.UNRESOLVED)
    rejected = assessed_binding(
        BindingStatus.REJECTED,
        envelope=envelope(record_id="record-sha256:" + "e" * 64),
        conflicting_record_ids=(CONFLICT_ID,),
    )

    with pytest.raises(BindingRecordValidationError, match="branch"):
        resolve_terminal_binding((claim, unresolved, rejected))


def test_missing_superseded_record_is_not_inferred_from_production_order() -> None:
    claim = claimed_binding()
    assessment = assessed_binding(
        BindingStatus.UNRESOLVED,
        supersedes_record_id="record-sha256:" + "f" * 64,
    )

    with pytest.raises(BindingRecordValidationError, match="missing"):
        resolve_terminal_binding((claim, assessment))


def test_chain_requires_exactly_one_claim_root() -> None:
    first = claimed_binding()
    second = claimed_binding(
        envelope=envelope(record_id="record-sha256:" + "e" * 64)
    )

    with pytest.raises(BindingRecordValidationError, match="exactly one claim"):
        resolve_terminal_binding((first, second))


def test_chain_rejects_duplicate_record_identity() -> None:
    claim = claimed_binding()

    with pytest.raises(BindingRecordValidationError, match="record_id"):
        resolve_terminal_binding((claim, claim))


@pytest.mark.parametrize("changed_field", ["binding_key", "run_id", "resource"])
def test_chain_cannot_switch_binding_identity(changed_field: str) -> None:
    claim = claimed_binding()
    changes: dict[str, object] = {}
    if changed_field == "binding_key":
        changes["binding_key"] = "other_job"
    elif changed_field == "run_id":
        changes["envelope"] = CanonicalRecordEnvelope(
            schema_version="ambit.binding/v0.1",
            record_type=RecordType.BINDING,
            record_id=ASSESSMENT_ID,
            run_id="other-run",
            producer_id="binding-normalizer",
            producer_version="0.1",
            raw_evidence_references=(
                RawEvidenceReference("slurm", "line:2"),
            ),
        )
    else:
        changes["resource"] = ResourceReference(
            resource_type=ResourceType.SLURM_JOB,
            observed_identity="job:9999",
            canonical_identity="slurm-job:cluster-a:9999",
        )
    assessment = assessed_binding(BindingStatus.UNRESOLVED, **changes)

    with pytest.raises(BindingRecordValidationError, match=changed_field):
        resolve_terminal_binding((claim, assessment))


def test_empty_binding_chain_is_invalid() -> None:
    with pytest.raises(BindingRecordValidationError, match="empty"):
        resolve_terminal_binding(())
