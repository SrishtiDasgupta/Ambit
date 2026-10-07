from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.ambit.pilot_apptainer_invocation import (
    PilotApptainerInvocationDisposition,
    PilotApptainerInvocationQualification,
)
from src.ambit.pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_invocation_coordinator_linux import (
    DefaultPilotHarnessInvocationCoordinatorOperations,
)
from src.ambit.schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from src.ambit.storage.pilot_apptainer_invocation_barrier_store import (
    publish_apptainer_invocation_barrier,
)


RUN = "pilot-invocation-linux-001"
NONCE = "a" * 64


def deployment(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    coordination = tmp_path / "coordination"
    evidence = tmp_path / "evidence"
    coordination.mkdir(mode=0o700)
    evidence.mkdir(mode=0o700)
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
        os.geteuid(),
        Path("/opt/ambit/batch.json"),
        "c" * 64,
        coordination,
        evidence,
        ("white-lion-node3",),
        artifacts,
        100,
        120,
        600,
    )


def invocation() -> PilotApptainerInvocationPlan:
    return PilotApptainerInvocationPlan(
        RUN,
        NONCE,
        1,
        "d" * 64,
        "e" * 64,
        ("/opt/ambit/bin/worker", "/input", "/output"),
    )


def ready() -> ApptainerInvocationBarrierRecord:
    declared = invocation()
    return ApptainerInvocationBarrierRecord(
        ApptainerInvocationBarrierRecordType.READY,
        RUN,
        NONCE,
        1,
        declared.sif_sha256,
        declared.command_argv_sha256,
    )


def test_default_wait_reads_only_the_exact_ready_record(tmp_path: Path) -> None:
    deployed = deployment(tmp_path)
    publish_apptainer_invocation_barrier(deployed.coordination_root, ready())

    observed = DefaultPilotHarnessInvocationCoordinatorOperations().wait_ready(
        deployed, invocation()
    )

    assert observed == ready()


def test_default_wait_is_bounded(tmp_path: Path) -> None:
    ticks = iter((0.0, 600.0))
    operations = DefaultPilotHarnessInvocationCoordinatorOperations(
        monotonic=lambda: next(ticks),
        sleep=lambda _seconds: None,
    )

    with pytest.raises(TimeoutError, match="invocation-ready"):
        operations.wait_ready(deployment(tmp_path), invocation())


class Uids:
    def __init__(self) -> None:
        self.current = 0
        self.changes: list[int] = []

    def geteuid(self) -> int:
        return self.current

    def seteuid(self, value: int) -> None:
        self.changes.append(value)
        self.current = value


def test_release_is_published_as_the_verified_job_user(tmp_path: Path) -> None:
    deployed = deployment(tmp_path)
    uids = Uids()
    operations = DefaultPilotHarnessInvocationCoordinatorOperations(
        uid_system=uids
    )
    qualified = PilotApptainerInvocationQualification(
        PilotApptainerInvocationDisposition.QUALIFIED,
        "apptainer-invocation-sha256:" + "f" * 64,
        (),
        "exact-worker-argv-bound",
    )

    released = operations.publish_release(
        deployed,
        invocation(),
        qualified,
        os.geteuid(),
    )

    assert released.record_type is ApptainerInvocationBarrierRecordType.RELEASE
    assert released.invocation_identity == qualified.invocation_identity
    assert uids.changes == [os.geteuid(), 0]
