from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_harness_invocation_coordinator import (
    PilotHarnessInvocationCoordinationDisposition,
    PilotHarnessInvocationCoordinationResult,
)
from src.ambit.pilot_harness_deployment_plan import (
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_invocation_transition import (
    PilotHarnessInvocationTransitionError,
    record_pilot_harness_qualified_invocation,
)
from src.ambit.schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from src.ambit.schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
)
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from src.ambit.storage.pilot_harness_journal_store import (
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)
from tests.ambit.test_pilot_harness_invocation_coordinator import (
    coordinated,
    deployment,
    invocation,
    process_capture,
    GATE_PID,
)
from tests.ambit.test_pilot_harness_journal_records import full_journal


NOW = datetime(2026, 10, 7, 18, tzinfo=timezone.utc)


@dataclass
class Clock:
    def clock(self):
        return NOW


def _v02_step(tmp_path):
    p = deployment(tmp_path)
    source = full_journal()[:6]
    records = []
    for item in source:
        previous = records[-1] if records else None
        records.append(
            replace(
                item,
                run_id=p.run_id,
                nonce=p.nonce,
                plan_sha256=pilot_harness_deployment_plan_sha256(p),
                node_name="white-lion-node3",
                job_id=None if item.phase is PilotHarnessPhase.STARTED else 14140,
                step_id=(
                    "14140.0"
                    if item.phase
                    in (
                        PilotHarnessPhase.STEP_VERIFIED,
                        PilotHarnessPhase.WORKLOAD_RELEASED,
                    )
                    else None
                ),
                schema_version=PILOT_HARNESS_TRANSITION_SCHEMA_V02,
                previous_record_sha256=(
                    None
                    if previous is None
                    else hashlib.sha256(
                        encode_pilot_harness_transition(previous)
                    ).hexdigest()
                ),
            )
        )
    journal = p.evidence_root / "journal"
    journal.mkdir(mode=0o700)
    journal.chmod(0o700)
    for item in records:
        append_pilot_harness_transition(journal, item)
    step = coordinated(
        process_capture(GATE_PID, mount_namespace=1002, executable_sha256="9" * 64)
    )
    step = replace(
        step,
        collector_session=replace(step.collector_session, transition=records[3]),
        evidence_sha256=records[-1].step_verification_sha256,
    )
    return p, step


def _released(step, *, digest="8" * 64):
    declared = invocation()
    ready = ApptainerInvocationBarrierRecord(
        ApptainerInvocationBarrierRecordType.READY,
        declared.run_id,
        declared.nonce,
        declared.invocation_ordinal,
        declared.sif_sha256,
        declared.command_argv_sha256,
    )
    qualification = type(
        "Qualification",
        (),
        {"invocation_identity": "apptainer-invocation-sha256:" + "9" * 64},
    )()
    release = ApptainerInvocationBarrierRecord(
        ApptainerInvocationBarrierRecordType.RELEASE,
        declared.run_id,
        declared.nonce,
        declared.invocation_ordinal,
        declared.sif_sha256,
        declared.command_argv_sha256,
        qualification.invocation_identity,
    )
    return PilotHarnessInvocationCoordinationResult(
        PilotHarnessInvocationCoordinationDisposition.RELEASED,
        step.collector_session,
        ready,
        release,
        qualification,
        digest,
        None,
    )


def test_qualified_evidence_is_appended_after_workload_release(tmp_path) -> None:
    p, step = _v02_step(tmp_path)
    released = read_pilot_harness_journal(p.evidence_root / "journal")[-1]

    result = record_pilot_harness_qualified_invocation(
        p, step, _released(step), operations=Clock()
    )

    assert result.phase is PilotHarnessPhase.INVOCATION_QUALIFIED
    assert result.transition.invocation_evidence_sha256 == "8" * 64
    assert result.workload_released_transition == released
    assert read_pilot_harness_journal(p.evidence_root / "journal")[-1] == result.transition


def test_rejected_or_unsealed_invocation_never_advances_journal(tmp_path) -> None:
    p, step = _v02_step(tmp_path)
    before = read_pilot_harness_journal(p.evidence_root / "journal")

    rejected = replace(
        _released(step),
        disposition=PilotHarnessInvocationCoordinationDisposition.REJECTED,
        collector_session=None,
        release=None,
        failure_code="invocation-rejected",
    )
    with pytest.raises(PilotHarnessInvocationTransitionError):
        record_pilot_harness_qualified_invocation(p, step, rejected, operations=Clock())
    assert read_pilot_harness_journal(p.evidence_root / "journal") == before

    with pytest.raises(PilotHarnessInvocationTransitionError):
        record_pilot_harness_qualified_invocation(
            p, step, _released(step, digest=None), operations=Clock()
        )
    assert read_pilot_harness_journal(p.evidence_root / "journal") == before
