from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import InitiatorReference, InitiatorType
from src.ambit.schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V02,
    ContainerState,
    ProcessState,
    SlurmJobState,
    StateChangeRecord,
    StateChangeRecordValidationError,
    StateEvidenceKind,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStage,
    WorkflowStageV02,
)


RECORD_ID = "record-sha256:" + "a" * 64
RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"


def envelope(
    *,
    record_type: RecordType = RecordType.STATE_CHANGE,
    schema_version: str = "ambit.state-change/v0.1",
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=RECORD_ID,
        run_id=RUN_ID,
        producer_id="state-normalizer",
        producer_version="0.1",
        raw_evidence_references=(RawEvidenceReference("slurm", "line:4"),),
    )


def controller() -> InitiatorReference:
    return InitiatorReference(
        initiator_type=InitiatorType.CONTROLLER,
        observed_identity="pid:901",
        canonical_identity="controller:C1",
    )


def subject(
    subject_type: StateSubjectType = StateSubjectType.SLURM_JOB,
) -> StateSubjectReference:
    identities = {
        StateSubjectType.RUN: (RUN_ID, f"run:{RUN_ID}"),
        StateSubjectType.SLURM_JOB: ("job:4182", "slurm-job:cluster-a:4182"),
        StateSubjectType.CONTAINER: ("instance:pilot", "container:K1"),
        StateSubjectType.PROCESS: ("pid:1260", "process:P1"),
        StateSubjectType.TASK: ("task:csv-summary", "task:csv-summary:v1"),
    }
    observed, canonical = identities[subject_type]
    return StateSubjectReference(subject_type, observed, canonical)


def observed_slurm_change(**changes: object) -> StateChangeRecord:
    values = {
        "envelope": envelope(),
        "subject": subject(),
        "state_family": StateFamily.SLURM_JOB,
        "previous_state": SlurmJobState.PENDING,
        "new_state": SlurmJobState.RUNNING,
        "evidence_kind": StateEvidenceKind.OBSERVED,
        "proposer": None,
        "native_state": "RUNNING",
    }
    values.update(changes)
    return StateChangeRecord(**values)


def proposed_workflow_change(**changes: object) -> StateChangeRecord:
    values = {
        "envelope": envelope(),
        "subject": subject(StateSubjectType.RUN),
        "state_family": StateFamily.WORKFLOW,
        "previous_state": WorkflowStage.PREPARE,
        "new_state": WorkflowStage.SUBMIT,
        "evidence_kind": StateEvidenceKind.PROPOSED,
        "proposer": controller(),
        "native_state": None,
    }
    values.update(changes)
    return StateChangeRecord(**values)


def test_observed_component_transition_is_representable() -> None:
    value = observed_slurm_change()

    assert value.previous_state is SlurmJobState.PENDING
    assert value.new_state is SlurmJobState.RUNNING
    assert value.proposer is None


def test_proposed_workflow_marker_is_explicitly_untrusted() -> None:
    value = proposed_workflow_change()

    assert value.evidence_kind is StateEvidenceKind.PROPOSED
    assert value.proposer == controller()


def test_state_change_requires_state_change_envelope() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="record_type"):
        observed_slurm_change(envelope=envelope(record_type=RecordType.OPERATION))


def test_state_change_requires_v01_schema() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="schema_version"):
        observed_slurm_change(
            envelope=envelope(schema_version="ambit.operation/v0.1")
        )


@pytest.mark.parametrize("field", ["observed_identity", "canonical_identity"])
def test_subject_rejects_blank_identity_when_present(field: str) -> None:
    values = {
        "subject_type": StateSubjectType.PROCESS,
        "observed_identity": "pid:1260",
        "canonical_identity": "process:P1",
    }
    values[field] = " "
    with pytest.raises(StateChangeRecordValidationError, match=field):
        StateSubjectReference(**values)


def test_subject_may_lack_canonical_identity() -> None:
    value = StateSubjectReference(
        subject_type=StateSubjectType.PROCESS,
        observed_identity="pid:1260",
        canonical_identity=None,
    )

    assert value.canonical_identity is None


@pytest.mark.parametrize("state", list(WorkflowStage))
def test_every_v01_workflow_stage_is_representable(state: WorkflowStage) -> None:
    value = proposed_workflow_change(previous_state=None, new_state=state)
    assert value.new_state is state


@pytest.mark.parametrize("state", list(SlurmJobState))
def test_every_v01_slurm_state_is_representable(state: SlurmJobState) -> None:
    value = observed_slurm_change(previous_state=None, new_state=state)
    assert value.new_state is state


@pytest.mark.parametrize("state", list(ContainerState))
def test_every_v01_container_state_is_representable(state: ContainerState) -> None:
    value = observed_slurm_change(
        subject=subject(StateSubjectType.CONTAINER),
        state_family=StateFamily.CONTAINER,
        previous_state=None,
        new_state=state,
    )
    assert value.new_state is state


@pytest.mark.parametrize("state", list(ProcessState))
def test_every_v01_process_state_is_representable(state: ProcessState) -> None:
    value = observed_slurm_change(
        subject=subject(StateSubjectType.PROCESS),
        state_family=StateFamily.PROCESS,
        previous_state=None,
        new_state=state,
    )
    assert value.new_state is state


def test_unknown_previous_state_remains_absent() -> None:
    assert observed_slurm_change(previous_state=None).previous_state is None


def test_known_transition_must_change_state() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="must differ"):
        observed_slurm_change(
            previous_state=SlurmJobState.RUNNING,
            new_state=SlurmJobState.RUNNING,
        )


@pytest.mark.parametrize(
    ("state_family", "subject_type"),
    [
        (StateFamily.WORKFLOW, StateSubjectType.SLURM_JOB),
        (StateFamily.SLURM_JOB, StateSubjectType.RUN),
        (StateFamily.CONTAINER, StateSubjectType.PROCESS),
        (StateFamily.PROCESS, StateSubjectType.CONTAINER),
    ],
)
def test_state_family_must_match_subject(
    state_family: StateFamily, subject_type: StateSubjectType
) -> None:
    with pytest.raises(StateChangeRecordValidationError, match="subject"):
        observed_slurm_change(
            subject=subject(subject_type),
            state_family=state_family,
        )


def test_new_state_must_belong_to_declared_family() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="new_state"):
        observed_slurm_change(new_state=ContainerState.STARTED)


def test_previous_state_must_belong_to_declared_family() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="previous_state"):
        observed_slurm_change(previous_state=ProcessState.STARTED)


def test_proposed_marker_is_limited_to_workflow_family() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="proposed"):
        observed_slurm_change(
            evidence_kind=StateEvidenceKind.PROPOSED,
            proposer=controller(),
        )


def test_observed_transition_cannot_claim_workflow_state() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="workflow"):
        proposed_workflow_change(
            evidence_kind=StateEvidenceKind.OBSERVED,
            proposer=None,
        )


def test_proposed_marker_requires_controller_proposer() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="proposer"):
        proposed_workflow_change(proposer=None)

    process = InitiatorReference(
        initiator_type=InitiatorType.PROCESS,
        observed_identity="pid:1260",
        canonical_identity="process:P1",
    )
    with pytest.raises(StateChangeRecordValidationError, match="controller"):
        proposed_workflow_change(proposer=process)


def test_observed_transition_forbids_proposer() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="proposer"):
        observed_slurm_change(proposer=controller())


def test_blank_native_state_is_rejected() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="native_state"):
        observed_slurm_change(native_state=" ")


def test_terminal_result_is_not_a_workflow_stage() -> None:
    values = {state.value for state in WorkflowStage}
    assert "terminal-success" not in values
    assert "terminal-failure" not in values


def test_state_change_record_is_immutable() -> None:
    value = observed_slurm_change()
    with pytest.raises(FrozenInstanceError):
        value.new_state = SlurmJobState.COMPLETED  # type: ignore[misc]


def test_state_change_does_not_contain_reconstruction_or_outcome() -> None:
    value = observed_slurm_change()

    assert not hasattr(value, "reconstructed_workflow_state")
    assert not hasattr(value, "task_result")
    assert not hasattr(value, "trace_quality")
    assert not hasattr(value, "classification")


@pytest.mark.parametrize("state", list(WorkflowStageV02))
def test_v02_represents_every_required_workflow_state(
    state: WorkflowStageV02,
) -> None:
    value = proposed_workflow_change(
        envelope=envelope(schema_version=STATE_CHANGE_SCHEMA_V02),
        previous_state=None,
        new_state=state,
    )
    assert value.new_state is state


def test_v01_cannot_silently_admit_the_v02_state_vocabulary() -> None:
    with pytest.raises(StateChangeRecordValidationError, match="new_state"):
        proposed_workflow_change(new_state=WorkflowStageV02.DIAGNOSE)


def test_task_result_state_is_observed_and_v02_only() -> None:
    values = {
        "envelope": envelope(schema_version=STATE_CHANGE_SCHEMA_V02),
        "subject": subject(StateSubjectType.TASK),
        "state_family": StateFamily.TASK_RESULT,
        "previous_state": None,
        "new_state": TaskResultState.VALIDATED_SUCCESS,
        "evidence_kind": StateEvidenceKind.OBSERVED,
        "proposer": None,
        "native_state": "valid",
    }
    assert StateChangeRecord(**values).new_state is TaskResultState.VALIDATED_SUCCESS
    values["envelope"] = envelope()
    with pytest.raises(StateChangeRecordValidationError, match="v0.2"):
        StateChangeRecord(**values)
