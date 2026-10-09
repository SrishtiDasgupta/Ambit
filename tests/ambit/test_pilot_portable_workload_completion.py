from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_harness_outcome import (
    PILOT_HARNESS_OUTCOME_SCHEMA_V01,
    PilotHarnessOutcome,
)
from src.ambit.pilot_harness_deployment_plan import (
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_portable_workload_completion import (
    PilotPortableWorkloadCompletionError,
    verify_pilot_portable_workload_completion,
)
from src.ambit.storage.json_pilot_harness_deployment_plan import (
    encode_pilot_harness_deployment_plan,
)
from src.ambit.storage.pilot_harness_workload_completion_evidence_store import (
    materialize_pilot_harness_workload_completion_evidence,
)
from tests.ambit.test_pilot_harness_workload_completion_linux import (
    NOW,
    NODE,
    Runner,
    accounting_payload,
    plan,
    ready,
    release,
    task_files,
    transition,
)


def _sealed_source(tmp_path: Path):
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)
    from src.ambit.pilot_harness_workload_completion_linux import (
        collect_pilot_harness_linux_workload_completion,
    )

    capture = collect_pilot_harness_linux_workload_completion(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=Runner(accounting_payload()),
        clock=lambda: NOW,
    )
    completion_sha256 = materialize_pilot_harness_workload_completion_evidence(
        deployment,
        ready(),
        release(),
        transition(deployment),
        capture,
        input_path=input_path,
        output_path=output_path,
    )
    preflight = deployment.evidence_root / "preflight"
    preflight.mkdir(mode=0o700)
    plan_path = preflight / "deployment-plan.json"
    plan_path.write_bytes(encode_pilot_harness_deployment_plan(deployment))
    plan_path.chmod(0o400)
    outcome = PilotHarnessOutcome(
        run_id=deployment.run_id,
        nonce=deployment.nonce,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        collector_sealed_transition_sha256="1" * 64,
        job_id=capture.result.job_id,
        step_id=capture.result.step_id,
        node_name=NODE,
        job_verification_sha256="2" * 64,
        collector_context_sha256="3" * 64,
        step_verification_sha256="4" * 64,
        workload_completion_sha256=completion_sha256,
        collector_terminal_sha256="5" * 64,
        completed_at_utc=NOW,
        schema_version=PILOT_HARNESS_OUTCOME_SCHEMA_V01,
    )
    return deployment, outcome, capture


def test_portable_completion_reproduces_normalization_task_and_decision(
    tmp_path: Path,
) -> None:
    deployment, outcome, capture = _sealed_source(tmp_path)
    # Transport ownership/modes are not evidence semantics. The verifier creates a
    # private 0700/0400 snapshot before invoking the strict semantic verifier.
    completion = deployment.evidence_root / "workload-completion"
    for directory in (completion, *[path for path in completion.rglob("*") if path.is_dir()]):
        directory.chmod(0o755)
    for path in (item for item in completion.rglob("*") if item.is_file()):
        path.chmod(0o644)

    verified = verify_pilot_portable_workload_completion(
        deployment.evidence_root, outcome
    )

    assert verified.deployment_plan == deployment
    assert verified.completion.accounting == capture.accounting
    assert verified.completion.result == capture.result
    assert verified.completion.manifest_sha256 == outcome.workload_completion_sha256


@pytest.mark.parametrize("mutation", ("member", "symlink", "extra"))
def test_portable_completion_rejects_changed_or_inexact_evidence(
    tmp_path: Path, mutation: str
) -> None:
    deployment, outcome, _ = _sealed_source(tmp_path)
    completion = deployment.evidence_root / "workload-completion"
    if mutation == "member":
        path = completion / "task-output.json"
        path.chmod(0o600)
        path.write_bytes(path.read_bytes() + b" ")
    elif mutation == "symlink":
        path = completion / "task-output.json"
        target = deployment.evidence_root / "outside.json"
        target.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(target)
    else:
        (completion / "unindexed.json").write_bytes(b"{}\n")

    with pytest.raises(PilotPortableWorkloadCompletionError):
        verify_pilot_portable_workload_completion(deployment.evidence_root, outcome)


def test_portable_completion_rejects_plan_or_outcome_substitution(
    tmp_path: Path,
) -> None:
    deployment, outcome, _ = _sealed_source(tmp_path)

    with pytest.raises(PilotPortableWorkloadCompletionError, match="deployment plan"):
        verify_pilot_portable_workload_completion(
            deployment.evidence_root,
            replace(outcome, deployment_plan_sha256="9" * 64),
        )


def test_portable_completion_verifier_is_public() -> None:
    import src.ambit as ambit

    assert "verify_pilot_portable_workload_completion" in ambit.__all__
