from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_apptainer_invocation import (
    LinuxNamespaceIdentity,
    LinuxNamespaceKind,
    PilotApptainerInvocationCandidate,
    PilotApptainerInvocationDisposition,
    StableLinuxProcessSnapshot,
    qualify_apptainer_invocation,
)
from src.ambit.pilot_apptainer_invocation_linux import (
    ExactWitnessProcessDiscovery,
    RawLinuxNamespaceLink,
    StableLinuxProcessCapture,
)
from src.ambit.pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan
from src.ambit.pilot_harness_collector_activation import PilotHarnessCollectorSession
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_invocation_coordinator import (
    PilotHarnessInvocationCoordinationDisposition,
    coordinate_pilot_harness_apptainer_invocation,
)
from src.ambit.pilot_harness_step_coordinator import PilotHarnessStepCoordinationResult
from src.ambit.schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase
from src.ambit.storage.pilot_harness_invocation_evidence_store import (
    PilotHarnessInvocationEvidenceStoreError,
    materialize_pilot_harness_invocation_evidence,
    verify_pilot_harness_invocation_evidence,
)


RUN = "pilot-invocation-coordinator-001"
NONCE = "a" * 64
BOOT = "11111111-2222-4333-8444-555555555555"
UID = 39_200_065
JOB = 14140
STEP = f"{JOB}.0"
NODE = "white-lion-node3"
GATE_PID = 120
WITNESS_PID = 130
CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0"


def deployment(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    coordination = tmp_path / "coordination"
    evidence.mkdir()
    coordination.mkdir()
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/opt/ambit") / role.value,
            "1" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        RUN,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch-plan.json"),
        "2" * 64,
        coordination,
        evidence,
        (NODE,),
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
        "3" * 64,
        "4" * 64,
        ("/opt/ambit/bin/pilot-csv-summary", "/in.csv", "/out.json"),
    )


def process_capture(
    pid: int,
    *,
    mount_namespace: int,
    executable_sha256: str,
) -> StableLinuxProcessCapture:
    namespaces = tuple(
        LinuxNamespaceIdentity(
            kind,
            mount_namespace if kind is LinuxNamespaceKind.MOUNT else 10_000 + index,
        )
        for index, kind in enumerate(LinuxNamespaceKind)
    )
    raw = tuple(
        RawLinuxNamespaceLink(kind, f"{kind.value}:[{item.inode}]".encode())
        for kind, item in zip(LinuxNamespaceKind, namespaces)
    )
    stat = f"{pid} (pilot) S 1".encode() + b" 0" * 18 + f" {pid * 10} 0\n".encode()
    snapshot = StableLinuxProcessSnapshot(
        BOOT,
        pid,
        pid * 10,
        (UID,) * 4,
        CGROUP,
        22000,
        executable_sha256,
        namespaces,
        "5" * 64,
    )
    return StableLinuxProcessCapture(
        snapshot,
        stat,
        f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode(),
        f"0::{CGROUP}\n".encode(),
        f"/proc/{pid}/exe".encode(),
        raw,
        b"24 1 0:22 / / rw - ext4 /dev/vda1 rw\n",
        stat,
    )


def step_ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY,
        datetime(2026, 10, 7, tzinfo=timezone.utc),
        BarrierWriterIdentity(BarrierWriterRole.STEP_GATE, NODE, BOOT, GATE_PID, 1200),
        BarrierSubjectIdentity(
            "white-lion", JOB, STEP, NODE, BOOT, GATE_PID, 1200, CGROUP, 22000
        ),
    )


@dataclass
class Handle:
    stopped: bool = False


def coordinated(gate: StableLinuxProcessCapture) -> PilotHarnessStepCoordinationResult:
    session = PilotHarnessCollectorSession(
        Handle(), object(), object(), "6" * 64, object()
    )
    return PilotHarnessStepCoordinationResult(
        PilotHarnessPhase.WORKLOAD_RELEASED,
        session,
        step_ready(),
        object(),
        "7" * 64,
        gate,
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


@dataclass
class Operations:
    ready_record: ApptainerInvocationBarrierRecord = field(default_factory=ready)
    same_mount_namespace: bool = False
    events: list[str] = field(default_factory=list)

    def ensure_collector_alive(self, handle):
        self.events.append("collector-alive")

    def wait_ready(self, deployment, invocation):
        self.events.append("ready")
        return self.ready_record

    def discover_witness(self, deployment, step_root_cgroup_path, invocation):
        self.events.append(f"discover:{step_root_cgroup_path}")
        witness = process_capture(
            WITNESS_PID,
            mount_namespace=2002 if not self.same_mount_namespace else 1002,
            executable_sha256=invocation.witness_sha256,
        )
        return ExactWitnessProcessDiscovery((WITNESS_PID,), witness, ())

    def seal_evidence(
        self, deployment, invocation, coordinated, ready, discovery,
        candidate, qualification,
    ):
        self.events.append(f"seal:{qualification.disposition.value}")
        return "8" * 64

    def publish_release(self, deployment, invocation, qualification, verified_uid):
        self.events.append(f"release:{verified_uid}")
        return ApptainerInvocationBarrierRecord(
            ApptainerInvocationBarrierRecordType.RELEASE,
            invocation.run_id,
            invocation.nonce,
            invocation.invocation_ordinal,
            invocation.sif_sha256,
            invocation.command_argv_sha256,
            qualification.invocation_identity,
        )

    def stop_collector(self, handle):
        self.events.append("stop")
        handle.stopped = True


def test_qualified_invocation_is_sealed_before_release(tmp_path: Path) -> None:
    operations = Operations()
    result = coordinate_pilot_harness_apptainer_invocation(
        deployment(tmp_path),
        invocation(),
        coordinated(process_capture(GATE_PID, mount_namespace=1002, executable_sha256="9" * 64)),
        operations=operations,
    )

    assert result.disposition is PilotHarnessInvocationCoordinationDisposition.RELEASED
    assert result.qualification is not None
    assert result.qualification.disposition is PilotApptainerInvocationDisposition.QUALIFIED
    assert result.evidence_sha256 == "8" * 64
    assert result.collector_session is not None
    assert operations.events == [
        "collector-alive",
        "ready",
        f"discover:/system.slice/slurmstepd.scope/job_{JOB}/step_0",
        "seal:qualified",
        "collector-alive",
        f"release:{UID}",
    ]


def test_ready_binding_mismatch_stops_without_scanning_or_release(tmp_path: Path) -> None:
    operations = Operations(ready_record=replace(ready(), sif_sha256="f" * 64))
    result = coordinate_pilot_harness_apptainer_invocation(
        deployment(tmp_path),
        invocation(),
        coordinated(process_capture(GATE_PID, mount_namespace=1002, executable_sha256="9" * 64)),
        operations=operations,
    )

    assert result.disposition is PilotHarnessInvocationCoordinationDisposition.FAILED
    assert result.failure_code == "invocation-ready-binding-mismatch"
    assert operations.events == ["collector-alive", "ready", "stop"]


def test_rejected_namespace_evidence_is_sealed_but_never_released(
    tmp_path: Path,
) -> None:
    operations = Operations(same_mount_namespace=True)
    result = coordinate_pilot_harness_apptainer_invocation(
        deployment(tmp_path),
        invocation(),
        coordinated(process_capture(GATE_PID, mount_namespace=1002, executable_sha256="9" * 64)),
        operations=operations,
    )

    assert result.disposition is PilotHarnessInvocationCoordinationDisposition.REJECTED
    assert result.qualification is not None
    assert result.qualification.failures == ("mount-namespace-not-distinct",)
    assert result.evidence_sha256 == "8" * 64
    assert operations.events[-2:] == ["seal:rejected", "stop"]
    assert not any(event.startswith("release:") for event in operations.events)


def test_manifest_accounts_for_gate_witness_and_every_observed_peer(
    tmp_path: Path,
) -> None:
    deployed = deployment(tmp_path)
    declared = invocation()
    gate = process_capture(GATE_PID, mount_namespace=1002, executable_sha256="9" * 64)
    witness = process_capture(
        WITNESS_PID,
        mount_namespace=2002,
        executable_sha256=declared.witness_sha256,
    )
    peer = process_capture(140, mount_namespace=1002, executable_sha256="a" * 64)
    discovery = ExactWitnessProcessDiscovery(
        (WITNESS_PID, 140), witness, (peer,)
    )
    candidate = PilotApptainerInvocationCandidate(
        RUN,
        "white-lion",
        JOB,
        STEP,
        NODE,
        1,
        declared.sif_sha256,
        declared.command_argv_sha256,
        declared.witness_sha256,
        f"/system.slice/slurmstepd.scope/job_{JOB}",
        f"/system.slice/slurmstepd.scope/job_{JOB}/step_0",
        gate.snapshot,
        witness.snapshot,
    )
    qualification = qualify_apptainer_invocation(candidate)

    evidence = materialize_pilot_harness_invocation_evidence(
        deployed,
        declared,
        ready(),
        gate,
        discovery,
        candidate,
        qualification,
    )
    verified = verify_pilot_harness_invocation_evidence(evidence)

    assert verified.qualification_disposition == "qualified"
    assert verified.invocation_identity == qualification.invocation_identity
    assert (evidence / f"peers/{peer.snapshot.pid}/snapshot.json").is_file()
    assert (evidence / "manifest.json").is_file()
    with pytest.raises(PilotHarnessInvocationEvidenceStoreError):
        materialize_pilot_harness_invocation_evidence(
            deployed,
            declared,
            ready(),
            gate,
            discovery,
            candidate,
            qualification,
        )

    (evidence / "witness/status.bin").chmod(0o600)
    with pytest.raises(PilotHarnessInvocationEvidenceStoreError):
        verify_pilot_harness_invocation_evidence(evidence)
