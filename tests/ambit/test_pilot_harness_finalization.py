from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_collector_terminal_coordinator import (
    PilotHarnessCollectorTerminalCoordinationResult,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_finalization import (
    DefaultPilotHarnessFinalizationOperations,
    PilotHarnessFinalizationError,
    complete_pilot_harness_run,
)
from src.ambit.pilot_harness_outcome import (
    PilotHarnessOutcome,
    build_pilot_harness_outcome,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from src.ambit.storage.pilot_harness_journal_store import (
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)
from src.ambit.storage.pilot_harness_outcome_store import (
    PilotHarnessOutcomeStoreError,
    materialize_pilot_harness_outcome,
    verify_pilot_harness_outcome,
)


NOW = datetime(2026, 10, 6, 21, tzinfo=timezone.utc)
RUN = "pilot-final-001"
NONCE = "a" * 64
PLAN = "b" * 64
JOB = 14150
STEP = f"{JOB}.0"
NODE = "white-lion-node3"
BOOT = "11111111-2222-3333-4444-555555555555"


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    return PilotHarnessDeploymentPlan(
        run_id=RUN,
        nonce=NONCE,
        cluster_name="white-lion",
        expected_submitter_uid=39_200_065,
        batch_plan_path=tmp_path / "batch.json",
        batch_plan_sha256="1" * 64,
        coordination_root=tmp_path / "coordination",
        evidence_root=tmp_path / "evidence",
        eligible_nodes=(NODE,),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role,
                Path("/opt/ambit") / role.value,
                chr(ord("2") + index) * 64,
                0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
            )
            for index, role in enumerate(PilotHarnessArtifactRole)
        ),
        poll_interval_milliseconds=100,
        job_ready_timeout_seconds=120,
        workflow_timeout_seconds=600,
    )


def sealed(p: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=RUN,
        nonce=NONCE,
        plan_sha256=pilot_harness_deployment_plan_sha256(p),
        sequence_number=8,
        phase=PilotHarnessPhase.COLLECTOR_SEALED,
        created_at_utc=NOW,
        node_name=NODE,
        boot_id=BOOT,
        harness_pid=9001,
        process_start_ticks=123456,
        previous_record_sha256="9" * 64,
        job_id=JOB,
        step_id=STEP,
        verified_job_uid=39_200_065,
        collector_context_sha256="c" * 64,
        job_verification_sha256="d" * 64,
        step_verification_sha256="e" * 64,
        workload_completion_sha256="f" * 64,
        collector_terminal_sha256="7" * 64,
    )


def test_outcome_is_an_exact_index_of_the_sealed_run(tmp_path: Path) -> None:
    p = plan(tmp_path)
    transition = sealed(p)
    outcome = build_pilot_harness_outcome(p, transition, NOW + timedelta(seconds=1))

    assert outcome == PilotHarnessOutcome(
        run_id=RUN,
        nonce=NONCE,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(p),
        collector_sealed_transition_sha256=hashlib.sha256(
            encode_pilot_harness_transition(transition)
        ).hexdigest(),
        job_id=JOB,
        step_id=STEP,
        node_name=NODE,
        job_verification_sha256="d" * 64,
        collector_context_sha256="c" * 64,
        step_verification_sha256="e" * 64,
        workload_completion_sha256="f" * 64,
        collector_terminal_sha256="7" * 64,
        completed_at_utc=NOW + timedelta(seconds=1),
    )


def test_outcome_store_is_write_once_canonical_and_detects_tampering(
    tmp_path: Path,
) -> None:
    p = plan(tmp_path)
    p.evidence_root.mkdir(mode=0o700)
    transition = sealed(p)
    outcome = build_pilot_harness_outcome(p, transition, NOW + timedelta(seconds=1))
    digest = materialize_pilot_harness_outcome(p, transition, outcome)

    verified = verify_pilot_harness_outcome(p, transition)
    assert verified.outcome == outcome
    assert verified.sha256 == digest
    assert (p.evidence_root / "run-outcome.json").stat().st_mode & 0o777 == 0o400
    with pytest.raises(PilotHarnessOutcomeStoreError, match="already exists"):
        materialize_pilot_harness_outcome(p, transition, outcome)

    path = p.evidence_root / "run-outcome.json"
    path.chmod(0o600)
    path.write_bytes(path.read_bytes().replace(b'"node_name"', b'"node_namE"'))
    path.chmod(0o400)
    with pytest.raises(PilotHarnessOutcomeStoreError):
        verify_pilot_harness_outcome(p, transition)


def test_default_finalization_can_resume_after_outcome_was_already_sealed(
    tmp_path: Path,
) -> None:
    p = plan(tmp_path)
    p.evidence_root.mkdir(mode=0o700)
    transition = sealed(p)
    outcome = build_pilot_harness_outcome(p, transition, NOW + timedelta(seconds=1))
    expected = materialize_pilot_harness_outcome(p, transition, outcome)

    observed = DefaultPilotHarnessFinalizationOperations().seal(
        p, transition, outcome
    )

    assert observed == expected


@dataclass
class Operations:
    calls: list[str]
    digest: str = "8" * 64
    fail: bool = False

    def clock(self) -> datetime:
        self.calls.append("clock")
        return NOW + timedelta(seconds=1)

    def seal(self, p, transition, outcome) -> str:
        self.calls.append("seal")
        if self.fail:
            raise RuntimeError("injected")
        assert outcome == build_pilot_harness_outcome(
            p, transition, NOW + timedelta(seconds=1)
        )
        return self.digest


def journal_prefix(p: PilotHarnessDeploymentPlan, final: PilotHarnessTransition) -> None:
    directory = p.evidence_root / "journal"
    directory.mkdir(parents=True, mode=0o700)
    # The finalizer must validate the full chain. Build the preceding records by
    # using the already-tested fixture helper from the journal tests.
    from tests.ambit.test_pilot_harness_journal_records import full_journal

    source = full_journal()[:-1]
    remapped: list[PilotHarnessTransition] = []
    for index, item in enumerate(source):
        previous = remapped[-1] if remapped else None
        remapped.append(
            replace(
                item,
                run_id=p.run_id,
                nonce=p.nonce,
                plan_sha256=pilot_harness_deployment_plan_sha256(p),
                node_name=NODE,
                boot_id=BOOT,
                job_id=None if index == 0 else JOB,
                step_id=STEP if index >= 4 else None,
                previous_record_sha256=None
                if previous is None
                else hashlib.sha256(
                    encode_pilot_harness_transition(previous)
                ).hexdigest(),
            )
        )
    assert remapped[-1].phase is PilotHarnessPhase.COLLECTOR_SEALED
    for item in remapped:
        append_pilot_harness_transition(directory, item)


def terminal_result(p: PilotHarnessDeploymentPlan) -> PilotHarnessCollectorTerminalCoordinationResult:
    current = read_pilot_harness_journal(p.evidence_root / "journal")[-1]
    return PilotHarnessCollectorTerminalCoordinationResult(
        PilotHarnessPhase.COLLECTOR_SEALED,
        current,
        current.collector_terminal_sha256,
    )


def test_finalizer_seals_outcome_before_appending_completed(tmp_path: Path) -> None:
    p = plan(tmp_path)
    journal_prefix(p, sealed(p))
    operations = Operations([])

    result = complete_pilot_harness_run(
        p, terminal_result(p), operations=operations
    )

    assert result.phase is PilotHarnessPhase.COMPLETED
    assert result.outcome_sha256 == "8" * 64
    assert operations.calls == ["clock", "seal", "clock"]
    journal = read_pilot_harness_journal(p.evidence_root / "journal")
    assert journal[-1] == result.transition
    assert journal[-1].run_outcome_sha256 == "8" * 64


def test_finalizer_does_not_append_completed_when_outcome_sealing_fails(
    tmp_path: Path,
) -> None:
    p = plan(tmp_path)
    journal_prefix(p, sealed(p))

    with pytest.raises(PilotHarnessFinalizationError, match="outcome"):
        complete_pilot_harness_run(
            p, terminal_result(p), operations=Operations([], fail=True)
        )

    assert read_pilot_harness_journal(p.evidence_root / "journal")[-1].phase is (
        PilotHarnessPhase.COLLECTOR_SEALED
    )
