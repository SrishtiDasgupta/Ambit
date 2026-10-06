from __future__ import annotations

import stat
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_workload_release import (
    PilotHarnessWorkloadReleaseError,
    build_pilot_harness_workload_release,
    publish_pilot_harness_workload_release_as_uid,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition


RUN = "pilot-workload-release-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB = 14142
STEP = f"{JOB}.0"
UID = 39_200_065
NOW = datetime(2026, 10, 6, 19, tzinfo=timezone.utc)
WORKLOAD = BarrierWorkloadBinding("1" * 64, ("/usr/bin/apptainer", "exec", "pilot.sif"))


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/opt/ambit") / role.value,
            "b" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        RUN,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch.json"),
        "c" * 64,
        tmp_path / "coordination",
        tmp_path / "evidence",
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def step_ready() -> PilotBarrierRecord:
    identity = BarrierWriterIdentity(
        BarrierWriterRole.STEP_GATE, NODE, BOOT, 19_101, 2_000_101
    )
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY,
        NOW,
        identity,
        BarrierSubjectIdentity(
            "white-lion",
            JOB,
            STEP,
            NODE,
            BOOT,
            19_101,
            2_000_101,
            f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0",
            40_101,
        ),
    )


def verified(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        5,
        PilotHarnessPhase.STEP_VERIFIED,
        NOW,
        NODE,
        BOOT,
        9_001,
        123_456,
        "3" * 64,
        job_id=JOB,
        step_id=STEP,
        verified_job_uid=UID,
        collector_context_sha256="4" * 64,
        job_verification_sha256="5" * 64,
        step_verification_sha256="6" * 64,
    )


def test_release_binds_exact_verified_step_and_workload(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    release = build_pilot_harness_workload_release(
        deployment,
        step_ready(),
        verified(deployment),
        workload=WORKLOAD,
        created_at_utc=NOW,
    )

    assert release.record_type is BarrierRecordType.WORKLOAD_RELEASE
    assert release.subject == step_ready().subject
    assert release.workload_binding == WORKLOAD
    assert release.writer.role is BarrierWriterRole.ADMIN_HARNESS
    assert release.writer.pid == 9_001

    with pytest.raises(PilotHarnessWorkloadReleaseError):
        build_pilot_harness_workload_release(
            deployment,
            step_ready(),
            replace(
                verified(deployment),
                phase=PilotHarnessPhase.JOB_RELEASED,
                step_id=None,
                publication_fs_uid=UID,
                step_verification_sha256=None,
            ),
            workload=WORKLOAD,
            created_at_utc=NOW,
        )


@dataclass
class FakeUidSystem:
    euid: int = 0
    changes: list[int] = field(default_factory=list)

    def geteuid(self):
        return self.euid

    def seteuid(self, value):
        self.euid = value
        self.changes.append(value)

    def lstat(self, path):
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=UID)


def test_release_publication_uses_only_verified_uid_and_restores_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "coordination"
    root.mkdir()
    deployment = plan(tmp_path)
    release = build_pilot_harness_workload_release(
        deployment,
        step_ready(),
        verified(deployment),
        workload=WORKLOAD,
        created_at_utc=NOW,
    )
    system = FakeUidSystem()
    calls = []

    def publish(path, record):
        calls.append((path, record, system.euid))
        return path / "workload-release.json"

    result = publish_pilot_harness_workload_release_as_uid(
        root, release, UID, system=system, publisher=publish
    )

    assert result == root / "workload-release.json"
    assert calls == [(root, release, UID)]
    assert system.changes == [UID, 0]


def test_workload_release_contract_is_public() -> None:
    import src.ambit as ambit

    assert "build_pilot_harness_workload_release" in ambit.__all__
    assert "publish_pilot_harness_workload_release_as_uid" in ambit.__all__
