from __future__ import annotations

import dataclasses
import stat
from pathlib import Path

import pytest

import src.ambit.storage.pilot_harness_preflight_evidence_store as store_module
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
from src.ambit.pilot_harness_preflight_linux import (
    PilotHarnessClusterProbeCapture,
    PilotHarnessLinuxPreflightCapture,
)
from src.ambit.storage.json_pilot_harness_preflight import (
    encode_pilot_harness_cluster_probe_metadata,
    encode_pilot_harness_preflight_result,
)
from src.ambit.storage.pilot_harness_preflight_evidence_store import (
    PilotHarnessPreflightEvidenceAlreadyExistsError,
    PilotHarnessPreflightEvidenceFiles,
    PilotHarnessPreflightEvidenceStoreError,
    materialize_pilot_harness_preflight_evidence,
    verify_pilot_harness_preflight_evidence,
)


def regular(path: Path, uid: int, mode: int, digest: str) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.REGULAR,
        owner_uid=uid,
        mode=mode,
        sha256=digest,
    )


def capture(tmp_path: Path, *, effective_uid: int = 0) -> PilotHarnessLinuxPreflightCapture:
    evidence_parent = tmp_path / "evidence"
    evidence_parent.mkdir(mode=0o700)
    roles = tuple(PilotHarnessArtifactRole)
    paths = tuple(Path(f"/opt/ambit/artifact-{index}") for index in range(7))
    modes = (0o555, 0o755, 0o555, 0o444, 0o755, 0o755, 0o755)
    plan = PilotHarnessDeploymentPlan(
        run_id="ambit-pilot-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        expected_submitter_uid=39200065,
        batch_plan_path=Path("/var/lib/ambit/pilot/plans/batch.json"),
        batch_plan_sha256="1" * 64,
        coordination_root=Path("/shared/pilot/coordination"),
        evidence_root=evidence_parent / "ambit-pilot-001",
        eligible_nodes=("white-lion-node1",),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role=role,
                path=path,
                sha256=str(index) * 64,
                mode=mode,
            )
            for index, (role, path, mode) in enumerate(
                zip(roles, paths, modes), start=2
            )
        ),
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )
    plan_sha256 = pilot_harness_deployment_plan_sha256(plan)
    scontrol = next(
        binding
        for binding in plan.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    )
    probe = PilotHarnessClusterProbeCapture(
        status=PilotHarnessClusterProbeStatus.SUCCEEDED,
        argv=(str(scontrol.path), "show", "config"),
        timeout_seconds=10,
        exit_code=0,
        stdout=b"ClusterName = white-lion\n",
        stderr=b"",
    )
    observation = PilotHarnessPreflightObservation(
        deployment_plan_sha256=plan_sha256,
        effective_uid=effective_uid,
        node_name="white-lion-node1",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        cluster_probe_status=probe.status,
        cluster_name="white-lion",
        cgroup_filesystem="cgroup2fs",
        kernel_release="5.15.0-194-generic",
        kernel_btf=regular(Path("/sys/kernel/btf/vmlinux"), 0, 0o444, "a" * 64),
        batch_plan=regular(plan.batch_plan_path, 0, 0o400, plan.batch_plan_sha256),
        coordination_root=PilotHarnessPathObservation(
            path=plan.coordination_root,
            kind=PilotHarnessPathKind.DIRECTORY,
            owner_uid=plan.expected_submitter_uid,
            mode=0o700,
            sha256=None,
        ),
        evidence_root=PilotHarnessPathObservation(
            path=plan.evidence_root,
            kind=PilotHarnessPathKind.MISSING,
            owner_uid=None,
            mode=None,
            sha256=None,
        ),
        evidence_parent=PilotHarnessPathObservation(
            path=evidence_parent,
            kind=PilotHarnessPathKind.DIRECTORY,
            owner_uid=0,
            mode=0o700,
            sha256=None,
        ),
        artifacts=tuple(
            regular(binding.path, 0, binding.mode, binding.sha256)
            for binding in plan.artifacts
        ),
    )
    result = evaluate_pilot_harness_preflight(plan, observation)
    return PilotHarnessLinuxPreflightCapture(
        plan=plan,
        deployment_plan_file=regular(
            Path("/var/lib/ambit/pilot/plans/deployment.json"),
            0,
            0o400,
            plan_sha256,
        ),
        observation=observation,
        cluster_probe=probe,
        result=result,
    )


def test_materialization_writes_private_manifest_committed_package(tmp_path: Path) -> None:
    expected = capture(tmp_path)
    files = materialize_pilot_harness_preflight_evidence(expected)

    assert files.root == expected.plan.evidence_root
    assert files.preflight.name == "preflight"
    assert files.manifest.name == "preflight-manifest.json"
    assert stat.S_IMODE(files.root.stat().st_mode) == 0o700
    assert stat.S_IMODE(files.preflight.stat().st_mode) == 0o700
    for path in files.evidence_files:
        assert stat.S_IMODE(path.stat().st_mode) == 0o400
    verified = verify_pilot_harness_preflight_evidence(
        files.root, pilot_harness_deployment_plan_sha256(expected.plan)
    )
    assert verified.plan == expected.plan
    assert verified.observation == expected.observation
    assert verified.result == expected.result
    assert verified.cluster_probe.stdout == expected.cluster_probe.stdout
    assert not list(files.preflight.glob(".*.partial"))


def test_failed_preflight_is_valid_sealed_evidence(tmp_path: Path) -> None:
    expected = capture(tmp_path, effective_uid=1000)
    assert expected.result.disposition is PilotHarnessPreflightDisposition.FAIL

    files = materialize_pilot_harness_preflight_evidence(expected)
    verified = verify_pilot_harness_preflight_evidence(
        files.root, pilot_harness_deployment_plan_sha256(expected.plan)
    )

    assert verified.result == expected.result


def test_existing_evidence_root_is_never_replaced(tmp_path: Path) -> None:
    expected = capture(tmp_path)
    files = materialize_pilot_harness_preflight_evidence(expected)
    originals = {path: path.read_bytes() for path in files.evidence_files}

    with pytest.raises(PilotHarnessPreflightEvidenceAlreadyExistsError):
        materialize_pilot_harness_preflight_evidence(expected)
    assert {path: path.read_bytes() for path in originals} == originals


def test_manifest_is_last_and_failed_publication_retains_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = capture(tmp_path)
    real_link = store_module.os.link
    calls = 0

    def fail_third_link(source: Path, destination: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise OSError("injected publication failure")
        real_link(source, destination)

    monkeypatch.setattr(store_module.os, "link", fail_third_link)
    with pytest.raises(PilotHarnessPreflightEvidenceStoreError, match="partial retained"):
        materialize_pilot_harness_preflight_evidence(expected)

    preflight = expected.plan.evidence_root / "preflight"
    assert not (preflight / "preflight-manifest.json").exists()
    assert list(preflight.glob(".*.partial"))
    with pytest.raises(PilotHarnessPreflightEvidenceStoreError, match="manifest"):
        verify_pilot_harness_preflight_evidence(
            expected.plan.evidence_root,
            pilot_harness_deployment_plan_sha256(expected.plan),
        )


@pytest.mark.parametrize(
    "name",
    (
        "deployment-plan.json",
        "preflight-observation.json",
        "cluster-probe.json",
        "cluster-probe.stdout",
        "cluster-probe.stderr",
        "preflight-result.json",
        "preflight-manifest.json",
    ),
)
def test_verifier_rejects_permissive_or_changed_files(tmp_path: Path, name: str) -> None:
    expected = capture(tmp_path)
    files = materialize_pilot_harness_preflight_evidence(expected)
    path = files.preflight / name
    path.chmod(0o600)

    with pytest.raises(PilotHarnessPreflightEvidenceStoreError):
        verify_pilot_harness_preflight_evidence(
            files.root, pilot_harness_deployment_plan_sha256(expected.plan)
        )


def test_verifier_recomputes_result_instead_of_trusting_record(tmp_path: Path) -> None:
    expected = capture(tmp_path)
    files = materialize_pilot_harness_preflight_evidence(expected)
    changed_result = dataclasses.replace(
        expected.result,
        disposition=PilotHarnessPreflightDisposition.FAIL,
        failure_codes=(PilotHarnessPreflightFailureCode.NOT_ROOT,),
    )
    result_path = files.preflight / "preflight-result.json"
    result_path.chmod(0o600)
    result_path.write_bytes(encode_pilot_harness_preflight_result(changed_result))
    result_path.chmod(0o400)
    _rewrite_manifest(files, expected, PilotHarnessPreflightDisposition.FAIL.value)

    with pytest.raises(PilotHarnessPreflightEvidenceStoreError, match="reevaluation"):
        verify_pilot_harness_preflight_evidence(
            files.root, pilot_harness_deployment_plan_sha256(expected.plan)
        )


def _rewrite_manifest(
    files: PilotHarnessPreflightEvidenceFiles,
    expected: PilotHarnessLinuxPreflightCapture,
    disposition: str,
) -> None:
    payloads = {
        name: (files.preflight / name).read_bytes()
        for name in store_module._DATA_NAMES
    }
    manifest = store_module._manifest(
        pilot_harness_deployment_plan_sha256(expected.plan),
        disposition,
        payloads,
    )
    files.manifest.chmod(0o600)
    files.manifest.write_bytes(manifest)
    files.manifest.chmod(0o400)


def test_verifier_enforces_frozen_cluster_probe_timeout(tmp_path: Path) -> None:
    expected = capture(tmp_path)
    files = materialize_pilot_harness_preflight_evidence(expected)
    metadata = store_module.build_pilot_harness_cluster_probe_metadata(
        expected.cluster_probe
    )
    changed = dataclasses.replace(metadata, timeout_seconds=11)
    path = files.preflight / "cluster-probe.json"
    path.chmod(0o600)
    path.write_bytes(encode_pilot_harness_cluster_probe_metadata(changed))
    path.chmod(0o400)
    _rewrite_manifest(files, expected, expected.result.disposition.value)

    with pytest.raises(PilotHarnessPreflightEvidenceStoreError, match="command"):
        verify_pilot_harness_preflight_evidence(
            files.root, pilot_harness_deployment_plan_sha256(expected.plan)
        )


def test_store_contract_is_public() -> None:
    from src.ambit import storage

    assert (
        storage.materialize_pilot_harness_preflight_evidence
        is materialize_pilot_harness_preflight_evidence
    )
    assert (
        storage.verify_pilot_harness_preflight_evidence
        is verify_pilot_harness_preflight_evidence
    )
