"""Complete synthetic pilot source used by package-boundary tests."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_workload_completion_linux import (
    collect_pilot_harness_linux_workload_completion,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT,
    PILOT_CSV_SUMMARY_INPUT,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.slurm_snapshot_collector import SlurmCommandResult
from src.ambit.storage.json_pilot_harness_deployment_plan import (
    encode_pilot_harness_deployment_plan,
)
from src.ambit.storage.pilot_harness_workload_completion_evidence_store import (
    materialize_pilot_harness_workload_completion_evidence,
)
from tests.ambit.test_pilot_harness_workload_completion_linux import (
    accounting_payload,
)
from tests.ambit.test_pilot_process_scope_loader import (
    canonical,
    digest,
    sealed_tree,
    write_bound_journal,
)


_NOW = datetime(2026, 10, 6, 19, 30, tzinfo=timezone.utc)
_UID = 39_200_065
_JOB = 14135
_STEP = "14135.0"
_NODE = "white-lion-node1"
_BOOT = "22222222-2222-4222-8222-222222222222"


class _Runner:
    def __call__(self, argv: tuple[str, ...], timeout_seconds: int) -> SlurmCommandResult:
        assert argv == ("/usr/bin/sacct", "--json", "-j", str(_JOB))
        assert timeout_seconds == 10
        value = json.loads(accounting_payload())
        job = value["jobs"][0]
        job["job_id"] = _JOB
        job["nodes"] = _NODE
        for step in job["steps"]:
            step["step"]["id"] = _STEP
            step["nodes"]["range"] = _NODE
            step["nodes"]["list"] = [_NODE]
        return SlurmCommandResult(
            0,
            (json.dumps(value, separators=(",", ":")) + "\n").encode(),
            b"",
        )


def _plan(root: Path, outcome: dict[str, object]) -> PilotHarnessDeploymentPlan:
    return PilotHarnessDeploymentPlan(
        run_id=outcome["run_id"],
        nonce=outcome["nonce"],
        cluster_name="white-lion",
        expected_submitter_uid=_UID,
        batch_plan_path=Path("/opt/ambit/pilot-batch-plan.json"),
        batch_plan_sha256="a" * 64,
        coordination_root=root.parent / "coordination",
        evidence_root=root,
        eligible_nodes=(_NODE,),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role,
                Path("/usr/bin/sacct")
                if role is PilotHarnessArtifactRole.SACCT
                else Path("/usr/bin/scontrol")
                if role is PilotHarnessArtifactRole.SCONTROL
                else Path("/opt/ambit") / role.value,
                "bcdef0123456789"[index] * 64,
                0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
            )
            for index, role in enumerate(PilotHarnessArtifactRole)
        ),
        poll_interval_milliseconds=100,
        job_ready_timeout_seconds=120,
        workflow_timeout_seconds=600,
    )


def _subject() -> BarrierSubjectIdentity:
    return BarrierSubjectIdentity(
        "white-lion",
        _JOB,
        _STEP,
        _NODE,
        _BOOT,
        52_001,
        88_001,
        f"/system.slice/slurmstepd.scope/job_{_JOB}/step_0/user/task_0",
        44_001,
    )


def complete_sealed_tree(tmp_path: Path, *, with_parents: bool = False) -> Path:
    root = sealed_tree(tmp_path, with_parents=with_parents)
    outcome_path = root / "run-outcome.json"
    outcome = json.loads(outcome_path.read_bytes())
    deployment = _plan(root, outcome)
    plan_sha256 = pilot_harness_deployment_plan_sha256(deployment)

    terminal_manifest_path = root / "collector-terminal/manifest.json"
    terminal_manifest = json.loads(terminal_manifest_path.read_bytes())
    terminal_manifest["plan_sha256"] = plan_sha256
    terminal_manifest_path.write_bytes(canonical(terminal_manifest))

    preflight = root / "preflight"
    preflight.mkdir()
    (preflight / "deployment-plan.json").write_bytes(
        encode_pilot_harness_deployment_plan(deployment)
    )

    subject = _subject()
    step_ready = PilotBarrierRecord(
        deployment.run_id,
        deployment.nonce,
        BarrierRecordType.STEP_READY,
        _NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE, _NODE, _BOOT, 52_001, 88_001
        ),
        subject,
    )
    workload_release = PilotBarrierRecord(
        deployment.run_id,
        deployment.nonce,
        BarrierRecordType.WORKLOAD_RELEASE,
        _NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.ADMIN_HARNESS, _NODE, _BOOT, 40_001, 77_001
        ),
        subject,
        workload_binding=BarrierWorkloadBinding(
            "6" * 64, ("/usr/bin/apptainer", "exec", "/opt/ambit/pilot.sif")
        ),
    )
    released = PilotHarnessTransition(
        deployment.run_id,
        deployment.nonce,
        plan_sha256,
        6,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        _NOW,
        _NODE,
        _BOOT,
        40_001,
        77_001,
        "7" * 64,
        job_id=_JOB,
        step_id=_STEP,
        verified_job_uid=_UID,
        publication_fs_uid=_UID,
        collector_context_sha256=outcome["collector_context_sha256"],
        job_verification_sha256=outcome["job_verification_sha256"],
        step_verification_sha256=outcome["step_verification_sha256"],
    )
    input_path = root.parent / "task-input.csv"
    output_path = root.parent / "task-output.json"
    input_path.write_bytes(PILOT_CSV_SUMMARY_INPUT)
    output_path.write_bytes(PILOT_CSV_SUMMARY_EXPECTED_OUTPUT)
    capture = collect_pilot_harness_linux_workload_completion(
        deployment,
        step_ready,
        workload_release,
        released,
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=_NODE,
        runner=_Runner(),
        clock=lambda: _NOW,
    )
    workload_sha256 = materialize_pilot_harness_workload_completion_evidence(
        deployment,
        step_ready,
        workload_release,
        released,
        capture,
        input_path=input_path,
        output_path=output_path,
    )
    outcome["deployment_plan_sha256"] = plan_sha256
    outcome["collector_terminal_sha256"] = digest(terminal_manifest_path)
    outcome["workload_completion_sha256"] = workload_sha256
    outcome_path.write_bytes(canonical(outcome))
    write_bound_journal(root)
    return root
