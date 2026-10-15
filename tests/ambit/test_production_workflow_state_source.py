from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.production_workflow_state_source import (
    ProductionWorkflowStateSourceConfiguration,
    ProductionWorkflowStateSourceError,
    begin_production_workflow_state_source,
    verify_production_workflow_state_source,
)
from src.ambit.schemas.operation_records import InitiatorReference, InitiatorType
from src.ambit.schemas.state_change_records import (
    ProcessState,
    SlurmJobState,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStageV02,
)
from src.ambit.schemas.workflow_state import WorkflowStateEvidenceDisposition
from src.ambit.storage.jsonl_canonical_records import (
    decode_canonical_record_line,
)
from src.ambit.workflow_state_reconstruction import reconstruct_workflow_state


RUN_ID = "production-seven-channel-qualification-20261015-005"
HOST = "white-lion-node3"
BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"


def _clock() -> object:
    values = iter((10, 20, 30, 40, 50, 60, 70, 80, 90, 100))
    return lambda: next(values)


def _configuration(tmp_path: Path) -> ProductionWorkflowStateSourceConfiguration:
    return ProductionWorkflowStateSourceConfiguration(
        destination=tmp_path / "workflow-state-source",
        run_id=RUN_ID,
        source_host=HOST,
        boot_id=BOOT_ID,
        controller=InitiatorReference(
            InitiatorType.CONTROLLER,
            "linux-process-observed:292742ba-1227-4ef5-972e-12856c2032cd:99:100",
            "production-seven-channel-coordinator-sha256:" + "a" * 64,
        ),
    )


def _complete_source(tmp_path: Path):
    recorder = begin_production_workflow_state_source(
        _configuration(tmp_path), monotonic_ns=_clock()
    )
    running = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.SLURM_JOB,
            "slurm-job-observed:white-lion:14161",
            "slurm-job:white-lion:14161",
        ),
        state_family=StateFamily.SLURM_JOB,
        previous_state=None,
        new_state=SlurmJobState.RUNNING,
        native_state="RUNNING",
        evidence=(RawEvidenceReference("slurm-live", "job:14161"),),
    )
    recorder.propose(WorkflowStageV02.SUBMIT_OR_LAUNCH, causes=(running,))
    recorder.propose(WorkflowStageV02.MONITOR, causes=(running,))
    started = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.PROCESS,
            "linux-process-observed:292742ba-1227-4ef5-972e-12856c2032cd:101:102",
            "process:qualification-workload",
        ),
        state_family=StateFamily.PROCESS,
        previous_state=None,
        new_state=ProcessState.STARTED,
        native_state="ready",
        evidence=(RawEvidenceReference("workload-ready", "record"),),
    )
    recorder.propose(WorkflowStageV02.EXECUTE, causes=(started,))
    exited = recorder.observe(
        subject=started.subject,
        state_family=StateFamily.PROCESS,
        previous_state=ProcessState.STARTED,
        new_state=ProcessState.EXITED,
        native_state="exit:0",
        evidence=(RawEvidenceReference("workload-execution", "record"),),
    )
    recorder.propose(WorkflowStageV02.COLLECT_AND_VALIDATE, causes=(exited,))
    result = recorder.observe(
        subject=StateSubjectReference(
            StateSubjectType.TASK,
            "task:production-seven-channel-qualification",
            "task:production-seven-channel-qualification:v1",
        ),
        state_family=StateFamily.TASK_RESULT,
        previous_state=None,
        new_state=TaskResultState.VALIDATED_SUCCESS,
        native_state="validated-success",
        evidence=(RawEvidenceReference("qualification-oracle", "result"),),
    )
    recorder.propose(WorkflowStageV02.TERMINAL_SUCCESS, causes=(result,))
    return recorder.seal()


def test_seals_and_replays_chronological_journal_and_canonical_stream(
    tmp_path: Path,
) -> None:
    created = _complete_source(tmp_path)
    verified = verify_production_workflow_state_source(created.directory)

    assert verified == created
    assert created.clock_domain_id == f"boot:{BOOT_ID}"
    assert len(created.records) == 10
    journal_records = tuple(
        decode_canonical_record_line(line)
        for line in (created.directory / "workflow-state-journal.jsonl")
        .read_bytes()
        .splitlines(keepends=True)
    )
    assert tuple(item.envelope.source_sequence for item in journal_records) == tuple(
        range(1, 11)
    )
    canonical_records = tuple(
        decode_canonical_record_line(line)
        for line in (created.directory / "state-records.jsonl")
        .read_bytes()
        .splitlines(keepends=True)
    )
    assert tuple(item.envelope.record_id for item in canonical_records) == tuple(
        sorted(item.envelope.record_id for item in canonical_records)
    )
    timeline = reconstruct_workflow_state(
        canonical_records, clock_domain_id=created.clock_domain_id
    )
    assert tuple(item.disposition for item in timeline.intervals) == (
        WorkflowStateEvidenceDisposition.PROPOSED_ONLY,
        WorkflowStateEvidenceDisposition.CORROBORATED,
        WorkflowStateEvidenceDisposition.CORROBORATED,
        WorkflowStateEvidenceDisposition.CORROBORATED,
        WorkflowStateEvidenceDisposition.CORROBORATED,
        WorkflowStateEvidenceDisposition.CORROBORATED,
    )


def test_interrupted_source_remains_partial_and_cannot_be_reused(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)
    begin_production_workflow_state_source(
        configuration, monotonic_ns=_clock()
    )

    assert not configuration.destination.exists()
    assert configuration.destination.with_name(
        f"{configuration.destination.name}.partial"
    ).is_dir()
    with pytest.raises(FileExistsError):
        begin_production_workflow_state_source(
            configuration, monotonic_ns=_clock()
        )


def test_replay_rejects_manifest_consistent_canonical_stream_substitution(
    tmp_path: Path,
) -> None:
    created = _complete_source(tmp_path)
    stream = created.directory / "state-records.jsonl"
    stream.write_bytes(stream.read_bytes().replace(b'"RUNNING"', b'"PENDING"'))
    payloads = {
        path.name: path.read_bytes()
        for path in created.directory.iterdir()
        if path.name != "SHA256SUMS"
    }
    (created.directory / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        ),
        encoding="ascii",
    )

    with pytest.raises(ProductionWorkflowStateSourceError):
        verify_production_workflow_state_source(created.directory)


def test_seal_rejects_uncorroborated_terminal_success(tmp_path: Path) -> None:
    recorder = begin_production_workflow_state_source(
        _configuration(tmp_path), monotonic_ns=_clock()
    )
    recorder.propose(WorkflowStageV02.SUBMIT_OR_LAUNCH)
    recorder.propose(WorkflowStageV02.MONITOR)
    recorder.propose(WorkflowStageV02.EXECUTE)
    recorder.propose(WorkflowStageV02.COLLECT_AND_VALIDATE)
    recorder.propose(WorkflowStageV02.TERMINAL_SUCCESS)

    with pytest.raises(
        ProductionWorkflowStateSourceError, match="not fully corroborated"
    ):
        recorder.seal()


def test_replay_rejects_manifest_consistent_controller_metadata_substitution(
    tmp_path: Path,
) -> None:
    created = _complete_source(tmp_path)
    metadata_path = created.directory / "workflow-state-source.json"
    metadata = json.loads(metadata_path.read_bytes())
    metadata["controller"]["canonical_identity"] = "controller:substituted"
    metadata_path.write_text(
        json.dumps(metadata, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    payloads = {
        path.name: path.read_bytes()
        for path in created.directory.iterdir()
        if path.name != "SHA256SUMS"
    }
    (created.directory / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        ),
        encoding="ascii",
    )

    with pytest.raises(
        ProductionWorkflowStateSourceError, match="metadata disagrees"
    ):
        verify_production_workflow_state_source(created.directory)
