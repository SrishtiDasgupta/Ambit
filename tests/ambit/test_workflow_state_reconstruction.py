from __future__ import annotations

import json

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.operation_records import InitiatorReference, InitiatorType
from src.ambit.schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V01,
    STATE_CHANGE_SCHEMA_V02,
    SlurmJobState,
    StateChangeRecord,
    StateEvidenceKind,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStageV02,
)
from src.ambit.schemas.workflow_state import (
    WorkflowStateEvidenceDisposition,
    WorkflowStateResolutionDisposition,
)
from src.ambit.storage.json_workflow_state import (
    WorkflowStateDecodeError,
    decode_workflow_state_timeline,
    encode_workflow_state_timeline,
)
from src.ambit.workflow_state_reconstruction import (
    reconstruct_workflow_state,
    resolve_workflow_state,
)


RUN_ID = "run-production-001"
HOST = "controller-01"
CLOCK = "boot:40a16cbe-0803-4d0f-ae2b-b21eb259787a"


def _id(index: int) -> str:
    return f"record-sha256:{index:064x}"


def _envelope(
    index: int,
    schema: str,
    time_ns: int,
    *,
    causes: tuple[str, ...] = (),
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema,
        record_type=RecordType.STATE_CHANGE,
        record_id=_id(index),
        run_id=RUN_ID,
        producer_id="state-normalizer",
        producer_version="0.2",
        raw_evidence_references=(RawEvidenceReference("state-source", f"line:{index}"),),
        observed_monotonic_time_ns=time_ns,
        source_host=HOST,
        source_sequence=index,
        cause_record_ids=causes,
    )


def _observed(index: int, state: SlurmJobState, time_ns: int) -> StateChangeRecord:
    return StateChangeRecord(
        envelope=_envelope(index, STATE_CHANGE_SCHEMA_V01, time_ns),
        subject=StateSubjectReference(
            StateSubjectType.SLURM_JOB,
            "job:15001",
            "slurm-job:white-lion:15001",
        ),
        state_family=StateFamily.SLURM_JOB,
        previous_state=None,
        new_state=state,
        evidence_kind=StateEvidenceKind.OBSERVED,
        proposer=None,
        native_state=state.value.upper(),
    )


def _proposal(
    index: int,
    stage: WorkflowStageV02,
    previous: WorkflowStageV02 | None,
    time_ns: int,
    *,
    causes: tuple[str, ...] = (),
) -> StateChangeRecord:
    return StateChangeRecord(
        envelope=_envelope(
            index, STATE_CHANGE_SCHEMA_V02, time_ns, causes=causes
        ),
        subject=StateSubjectReference(
            StateSubjectType.RUN,
            RUN_ID,
            f"run:{RUN_ID}",
        ),
        state_family=StateFamily.WORKFLOW,
        previous_state=previous,
        new_state=stage,
        evidence_kind=StateEvidenceKind.PROPOSED,
        proposer=InitiatorReference(
            InitiatorType.CONTROLLER,
            "pid:901",
            "controller:deterministic",
        ),
        native_state=None,
    )


def _task_result(
    index: int, state: TaskResultState, time_ns: int
) -> StateChangeRecord:
    return StateChangeRecord(
        envelope=_envelope(index, STATE_CHANGE_SCHEMA_V02, time_ns),
        subject=StateSubjectReference(
            StateSubjectType.TASK,
            "task:csv-summary",
            "task:csv-summary:v1",
        ),
        state_family=StateFamily.TASK_RESULT,
        previous_state=None,
        new_state=state,
        evidence_kind=StateEvidenceKind.OBSERVED,
        proposer=None,
        native_state=state.value,
    )


def test_reconstructs_corroborated_state_without_trusting_prepare_marker() -> None:
    running = _observed(1, SlurmJobState.RUNNING, 190)
    unused = _observed(2, SlurmJobState.PENDING, 50)
    prepare = _proposal(3, WorkflowStageV02.PREPARE, None, 100)
    submit = _proposal(
        5,
        WorkflowStageV02.SUBMIT_OR_LAUNCH,
        WorkflowStageV02.PREPARE,
        120,
        causes=(running.envelope.record_id,),
    )
    monitor = _proposal(
        6,
        WorkflowStageV02.MONITOR,
        WorkflowStageV02.SUBMIT_OR_LAUNCH,
        150,
        causes=(running.envelope.record_id,),
    )
    execute = _proposal(
        4,
        WorkflowStageV02.EXECUTE,
        WorkflowStageV02.MONITOR,
        200,
        causes=(running.envelope.record_id,),
    )

    timeline = reconstruct_workflow_state(
        (execute, unused, running, prepare, submit, monitor), clock_domain_id=CLOCK
    )

    assert timeline.intervals[0].disposition is (
        WorkflowStateEvidenceDisposition.PROPOSED_ONLY
    )
    assert timeline.intervals[3].disposition is (
        WorkflowStateEvidenceDisposition.CORROBORATED
    )
    assert timeline.unassigned_observation_record_ids == (
        unused.envelope.record_id,
    )
    resolution = resolve_workflow_state(
        timeline,
        source_host=HOST,
        clock_domain_id=CLOCK,
        observed_monotonic_time_ns=250,
    )
    assert resolution.disposition is WorkflowStateResolutionDisposition.MATCHED
    assert resolution.interval == timeline.intervals[3]


def test_proposed_only_interval_never_becomes_a_contract_state() -> None:
    timeline = reconstruct_workflow_state(
        (_proposal(1, WorkflowStageV02.PREPARE, None, 100),),
        clock_domain_id=CLOCK,
    )

    resolution = resolve_workflow_state(
        timeline,
        source_host=HOST,
        clock_domain_id=CLOCK,
        observed_monotonic_time_ns=100,
    )
    assert resolution.disposition is (
        WorkflowStateResolutionDisposition.UNTRUSTED_INTERVAL
    )
    assert resolution.reason_code == "workflow-stage-proposed-only"


def test_terminal_success_conflicting_with_failed_job_is_explicit() -> None:
    failed = _observed(1, SlurmJobState.FAILED, 190)
    terminal = _proposal(
        2,
        WorkflowStageV02.TERMINAL_SUCCESS,
        None,
        200,
        causes=(failed.envelope.record_id,),
    )

    timeline = reconstruct_workflow_state(
        (failed, terminal), clock_domain_id=CLOCK
    )
    assert timeline.intervals[0].disposition is (
        WorkflowStateEvidenceDisposition.CONFLICTING
    )


def test_monotonic_state_is_not_joined_across_clock_domains() -> None:
    running = _observed(1, SlurmJobState.RUNNING, 90)
    execute = _proposal(
        2,
        WorkflowStageV02.EXECUTE,
        None,
        100,
        causes=(running.envelope.record_id,),
    )
    timeline = reconstruct_workflow_state(
        (running, execute), clock_domain_id=CLOCK
    )

    resolution = resolve_workflow_state(
        timeline,
        source_host=HOST,
        clock_domain_id="boot:different",
        observed_monotonic_time_ns=101,
    )
    assert resolution.disposition is (
        WorkflowStateResolutionDisposition.CLOCK_DOMAIN_MISMATCH
    )


def test_transition_discontinuity_is_retained_as_conflict() -> None:
    running = _observed(1, SlurmJobState.RUNNING, 190)
    prepare = _proposal(2, WorkflowStageV02.PREPARE, None, 100)
    execute = _proposal(
        3,
        WorkflowStageV02.EXECUTE,
        WorkflowStageV02.MONITOR,
        200,
        causes=(running.envelope.record_id,),
    )

    timeline = reconstruct_workflow_state(
        (prepare, running, execute), clock_domain_id=CLOCK
    )
    assert timeline.intervals[1].disposition is (
        WorkflowStateEvidenceDisposition.CONFLICTING
    )


def test_slurm_completion_does_not_prove_terminal_task_success() -> None:
    completed = _observed(1, SlurmJobState.COMPLETED, 90)
    prepare = _proposal(2, WorkflowStageV02.PREPARE, None, 10)
    submit = _proposal(
        3, WorkflowStageV02.SUBMIT_OR_LAUNCH, WorkflowStageV02.PREPARE, 20
    )
    monitor = _proposal(
        4, WorkflowStageV02.MONITOR, WorkflowStageV02.SUBMIT_OR_LAUNCH, 30
    )
    execute = _proposal(
        5, WorkflowStageV02.EXECUTE, WorkflowStageV02.MONITOR, 40
    )
    collect = _proposal(
        6,
        WorkflowStageV02.COLLECT_AND_VALIDATE,
        WorkflowStageV02.EXECUTE,
        95,
        causes=(completed.envelope.record_id,),
    )
    terminal = _proposal(
        7,
        WorkflowStageV02.TERMINAL_SUCCESS,
        WorkflowStageV02.COLLECT_AND_VALIDATE,
        100,
        causes=(completed.envelope.record_id,),
    )
    timeline = reconstruct_workflow_state(
        (completed, prepare, submit, monitor, execute, collect, terminal),
        clock_domain_id=CLOCK,
    )
    assert timeline.intervals[-2].disposition is (
        WorkflowStateEvidenceDisposition.CORROBORATED
    )
    assert timeline.intervals[-1].disposition is (
        WorkflowStateEvidenceDisposition.INSUFFICIENT
    )


def test_illegal_transition_is_conflicting_even_when_previous_state_agrees() -> None:
    result = _task_result(1, TaskResultState.VALIDATED_SUCCESS, 90)
    prepare = _proposal(2, WorkflowStageV02.PREPARE, None, 10)
    terminal = _proposal(
        3,
        WorkflowStageV02.TERMINAL_SUCCESS,
        WorkflowStageV02.PREPARE,
        100,
        causes=(result.envelope.record_id,),
    )

    timeline = reconstruct_workflow_state(
        (result, prepare, terminal), clock_domain_id=CLOCK
    )
    assert timeline.intervals[-1].disposition is (
        WorkflowStateEvidenceDisposition.CONFLICTING
    )


def test_validated_task_result_can_corroborate_terminal_success() -> None:
    result = _task_result(1, TaskResultState.VALIDATED_SUCCESS, 90)
    prepare = _proposal(2, WorkflowStageV02.PREPARE, None, 10)
    submit = _proposal(
        3, WorkflowStageV02.SUBMIT_OR_LAUNCH, WorkflowStageV02.PREPARE, 20
    )
    monitor = _proposal(
        4, WorkflowStageV02.MONITOR, WorkflowStageV02.SUBMIT_OR_LAUNCH, 30
    )
    execute = _proposal(
        5, WorkflowStageV02.EXECUTE, WorkflowStageV02.MONITOR, 40
    )
    collect = _proposal(
        6,
        WorkflowStageV02.COLLECT_AND_VALIDATE,
        WorkflowStageV02.EXECUTE,
        50,
    )
    terminal = _proposal(
        7,
        WorkflowStageV02.TERMINAL_SUCCESS,
        WorkflowStageV02.COLLECT_AND_VALIDATE,
        100,
        causes=(result.envelope.record_id,),
    )
    timeline = reconstruct_workflow_state(
        (result, prepare, submit, monitor, execute, collect, terminal),
        clock_domain_id=CLOCK,
    )
    assert timeline.intervals[-1].disposition is (
        WorkflowStateEvidenceDisposition.CORROBORATED
    )


def test_timeline_codec_is_canonical_and_rejects_reason_tampering() -> None:
    running = _observed(1, SlurmJobState.RUNNING, 90)
    execute = _proposal(
        2,
        WorkflowStageV02.EXECUTE,
        None,
        100,
        causes=(running.envelope.record_id,),
    )
    timeline = reconstruct_workflow_state(
        (running, execute), clock_domain_id=CLOCK
    )
    payload = encode_workflow_state_timeline(timeline)
    assert decode_workflow_state_timeline(payload) == timeline

    document = json.loads(payload)
    document["intervals"][0]["reason_code"] = "invented"
    tampered = (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    with pytest.raises(WorkflowStateDecodeError):
        decode_workflow_state_timeline(tampered)
