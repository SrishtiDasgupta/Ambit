from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPathObservation,
    PilotHarnessPreflightDisposition,
    PilotHarnessPreflightFailureCode,
    PilotHarnessPreflightObservation,
    evaluate_pilot_harness_preflight,
)


def deployment_plan() -> PilotHarnessDeploymentPlan:
    roles = tuple(PilotHarnessArtifactRole)
    paths = (
        "/var/lib/ambit/pilot/staging/ambit-pilot-001/ambit-pilot-harness-v01.pyz",
        "/usr/bin/python3.10",
        "/opt/ambit/ambit-process-collector-v01",
        "/opt/ambit/process_lifecycle_v01.bpf.o",
        "/usr/bin/scontrol",
        "/usr/bin/sacct",
        "/usr/lib/linux-tools-5.15.0-194/bpftool",
    )
    modes = (0o555, 0o755, 0o555, 0o444, 0o755, 0o755, 0o755)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role=role,
            path=Path(path),
            sha256=str(index) * 64,
            mode=mode,
        )
        for index, (role, path, mode) in enumerate(
            zip(roles, paths, modes), start=2
        )
    )
    return PilotHarnessDeploymentPlan(
        run_id="ambit-pilot-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        expected_submitter_uid=39200065,
        batch_plan_path=Path("/shared/pilot/input/pilot-batch-plan.json"),
        batch_plan_sha256="1" * 64,
        coordination_root=Path("/shared/pilot/coordination"),
        evidence_root=Path("/var/lib/ambit/pilot/ambit-pilot-001"),
        eligible_nodes=("white-lion-node1", "white-lion-node2"),
        artifacts=artifacts,
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )


def regular(path: Path, uid: int, mode: int, sha256: str) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.REGULAR,
        owner_uid=uid,
        mode=mode,
        sha256=sha256,
    )


def directory(path: Path, uid: int, mode: int) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.DIRECTORY,
        owner_uid=uid,
        mode=mode,
        sha256=None,
    )


def observation() -> PilotHarnessPreflightObservation:
    plan = deployment_plan()
    return PilotHarnessPreflightObservation(
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(plan),
        effective_uid=0,
        node_name="white-lion-node1",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        cluster_probe_status=PilotHarnessClusterProbeStatus.SUCCEEDED,
        cluster_name="white-lion",
        cgroup_filesystem="cgroup2fs",
        kernel_release="5.15.0-194-generic",
        kernel_btf=regular(
            Path("/sys/kernel/btf/vmlinux"), 0, 0o444, "a" * 64
        ),
        batch_plan=regular(
            plan.batch_plan_path,
            0,
            0o400,
            plan.batch_plan_sha256,
        ),
        coordination_root=directory(
            plan.coordination_root, plan.expected_submitter_uid, 0o700
        ),
        evidence_root=PilotHarnessPathObservation(
            path=plan.evidence_root,
            kind=PilotHarnessPathKind.MISSING,
            owner_uid=None,
            mode=None,
            sha256=None,
        ),
        evidence_parent=directory(plan.evidence_root.parent, 0, 0o700),
        artifacts=tuple(
            regular(binding.path, 0, binding.mode, binding.sha256)
            for binding in plan.artifacts
        ),
    )


def test_clean_preflight_passes_and_retains_environment_provenance() -> None:
    plan = deployment_plan()
    result = evaluate_pilot_harness_preflight(plan, observation())

    assert result.disposition is PilotHarnessPreflightDisposition.PASS
    assert result.failure_codes == ()
    assert result.deployment_plan_sha256 == pilot_harness_deployment_plan_sha256(plan)
    assert result.node_name == "white-lion-node1"
    assert result.boot_id == "292742ba-1227-4ef5-972e-12856c2032cd"
    assert result.kernel_release == "5.15.0-194-generic"
    assert result.kernel_btf_sha256 == "a" * 64


@pytest.mark.parametrize(
    ("changed", "code"),
    (
        ({"deployment_plan_sha256": "f" * 64}, PilotHarnessPreflightFailureCode.PLAN_MISMATCH),
        ({"effective_uid": 1000}, PilotHarnessPreflightFailureCode.NOT_ROOT),
        ({"node_name": "white-lion-node9"}, PilotHarnessPreflightFailureCode.NODE_NOT_ELIGIBLE),
        ({"cluster_name": "other"}, PilotHarnessPreflightFailureCode.CLUSTER_MISMATCH),
        ({"cgroup_filesystem": "tmpfs"}, PilotHarnessPreflightFailureCode.CGROUP_V2_UNAVAILABLE),
    ),
)
def test_identity_and_platform_mismatches_fail(
    changed: dict[str, object], code: PilotHarnessPreflightFailureCode
) -> None:
    observed = dataclasses.replace(observation(), **changed)
    result = evaluate_pilot_harness_preflight(deployment_plan(), observed)

    assert result.disposition is PilotHarnessPreflightDisposition.FAIL
    assert code in result.failure_codes


@pytest.mark.parametrize(
    ("field", "replacement", "code"),
    (
        (
            "kernel_btf",
            PilotHarnessPathKind.MISSING,
            PilotHarnessPreflightFailureCode.KERNEL_BTF_UNSAFE,
        ),
        (
            "batch_plan",
            PilotHarnessPathKind.SYMLINK,
            PilotHarnessPreflightFailureCode.BATCH_PLAN_UNSAFE,
        ),
        (
            "coordination_root",
            PilotHarnessPathKind.SYMLINK,
            PilotHarnessPreflightFailureCode.COORDINATION_ROOT_UNSAFE,
        ),
        (
            "evidence_root",
            PilotHarnessPathKind.DIRECTORY,
            PilotHarnessPreflightFailureCode.EVIDENCE_ROOT_EXISTS,
        ),
        (
            "evidence_parent",
            PilotHarnessPathKind.SYMLINK,
            PilotHarnessPreflightFailureCode.EVIDENCE_PARENT_UNSAFE,
        ),
    ),
)
def test_unsafe_filesystem_boundaries_fail(
    field: str,
    replacement: PilotHarnessPathKind,
    code: PilotHarnessPreflightFailureCode,
) -> None:
    original = getattr(observation(), field)
    if replacement is PilotHarnessPathKind.DIRECTORY:
        changed = directory(original.path, 0, 0o700)
    else:
        changed = PilotHarnessPathObservation(
            path=original.path,
            kind=replacement,
            owner_uid=None,
            mode=None,
            sha256=None,
        )
    result = evaluate_pilot_harness_preflight(
        deployment_plan(), dataclasses.replace(observation(), **{field: changed})
    )

    assert code in result.failure_codes


def test_submitter_ownership_and_batch_digest_are_both_enforced() -> None:
    observed = observation()
    wrong = regular(observed.batch_plan.path, 1000, 0o400, "f" * 64)
    result = evaluate_pilot_harness_preflight(
        deployment_plan(), dataclasses.replace(observed, batch_plan=wrong)
    )

    assert PilotHarnessPreflightFailureCode.BATCH_PLAN_UNSAFE in result.failure_codes
    assert PilotHarnessPreflightFailureCode.BATCH_PLAN_MISMATCH in result.failure_codes


@pytest.mark.parametrize(
    "status",
    (
        PilotHarnessClusterProbeStatus.FAILED,
        PilotHarnessClusterProbeStatus.TIMED_OUT,
        PilotHarnessClusterProbeStatus.SKIPPED_UNSAFE,
    ),
)
def test_unavailable_cluster_probe_is_distinct_from_cluster_mismatch(
    status: PilotHarnessClusterProbeStatus,
) -> None:
    observed = dataclasses.replace(
        observation(), cluster_probe_status=status, cluster_name=None
    )
    result = evaluate_pilot_harness_preflight(deployment_plan(), observed)

    assert PilotHarnessPreflightFailureCode.CLUSTER_PROBE_UNAVAILABLE in (
        result.failure_codes
    )
    assert PilotHarnessPreflightFailureCode.CLUSTER_MISMATCH not in result.failure_codes


def test_every_privileged_artifact_requires_exact_path_owner_mode_and_hash() -> None:
    observed = observation()
    changed_first = dataclasses.replace(
        observed.artifacts[0], owner_uid=1000, mode=0o755, sha256="f" * 64
    )
    result = evaluate_pilot_harness_preflight(
        deployment_plan(),
        dataclasses.replace(
            observed, artifacts=(changed_first, *observed.artifacts[1:])
        ),
    )

    assert PilotHarnessPreflightFailureCode.ARTIFACT_UNSAFE in result.failure_codes
    assert PilotHarnessPreflightFailureCode.ARTIFACT_MISMATCH in result.failure_codes


def test_preflight_reports_all_failures_in_stable_order() -> None:
    observed = dataclasses.replace(
        observation(),
        effective_uid=1000,
        node_name="white-lion-node9",
        cluster_name="other",
    )
    first = evaluate_pilot_harness_preflight(deployment_plan(), observed)
    second = evaluate_pilot_harness_preflight(deployment_plan(), observed)

    assert first == second
    assert first.failure_codes == (
        PilotHarnessPreflightFailureCode.NOT_ROOT,
        PilotHarnessPreflightFailureCode.NODE_NOT_ELIGIBLE,
        PilotHarnessPreflightFailureCode.CLUSTER_MISMATCH,
    )


def test_preflight_contract_is_public() -> None:
    import src.ambit as ambit

    assert ambit.evaluate_pilot_harness_preflight is evaluate_pilot_harness_preflight
    assert ambit.PilotHarnessPreflightObservation is PilotHarnessPreflightObservation
