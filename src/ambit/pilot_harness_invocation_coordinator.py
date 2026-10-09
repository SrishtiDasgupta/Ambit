"""Qualify one released Apptainer invocation before its worker may execute."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Generic, Protocol, TypeVar

from .pilot_apptainer_invocation import (
    PilotApptainerInvocationCandidate,
    PilotApptainerInvocationDisposition,
    PilotApptainerInvocationQualification,
    qualify_apptainer_invocation,
)
from .pilot_apptainer_invocation_linux import ExactWitnessProcessDiscovery
from .pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan
from .pilot_harness_collector_activation import (
    PilotHarnessCollectorHandle,
    PilotHarnessCollectorSession,
)
from .pilot_harness_dual_collector_activation import (
    ensure_pilot_harness_all_collectors_alive,
    stop_pilot_harness_all_collectors,
)
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_step_coordinator import PilotHarnessStepCoordinationResult
from .schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from .schemas.pilot_harness import PilotHarnessPhase


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessInvocationCoordinatorError(RuntimeError):
    """Raised when invocation coordination is called with an invalid chain."""


class PilotHarnessInvocationCoordinationDisposition(str, enum.Enum):
    RELEASED = "released"
    REJECTED = "rejected"
    TIMED_OUT = "timed-out"
    FAILED = "failed"


Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)


class PilotHarnessInvocationCoordinatorOperations(Protocol[Handle]):
    def ensure_collector_alive(self, handle: Handle) -> None: ...

    def wait_ready(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
    ) -> ApptainerInvocationBarrierRecord: ...

    def discover_witness(
        self,
        deployment: PilotHarnessDeploymentPlan,
        step_root_cgroup_path: str,
        invocation: PilotApptainerInvocationPlan,
    ) -> ExactWitnessProcessDiscovery: ...

    def seal_evidence(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
        coordinated: PilotHarnessStepCoordinationResult[Handle],
        ready: ApptainerInvocationBarrierRecord,
        discovery: ExactWitnessProcessDiscovery,
        candidate: PilotApptainerInvocationCandidate,
        qualification: PilotApptainerInvocationQualification,
    ) -> str: ...

    def publish_release(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
        qualification: PilotApptainerInvocationQualification,
        verified_uid: int,
    ) -> ApptainerInvocationBarrierRecord: ...

    def stop_collector(self, handle: Handle) -> None: ...


@dataclass(frozen=True)
class PilotHarnessInvocationCoordinationResult(Generic[Handle]):
    disposition: PilotHarnessInvocationCoordinationDisposition
    collector_session: PilotHarnessCollectorSession[Handle] | None
    ready: ApptainerInvocationBarrierRecord | None
    release: ApptainerInvocationBarrierRecord | None
    qualification: PilotApptainerInvocationQualification | None
    evidence_sha256: str | None
    failure_code: str | None


def _roots(cgroup_path: str, job_id: int, step_id: str) -> tuple[str, str]:
    path = PurePosixPath(cgroup_path)
    job_marker = f"job_{job_id}"
    step_marker = "step_" + step_id.split(".", 1)[1]
    job_indices = [i for i, item in enumerate(path.parts) if item == job_marker]
    step_indices = [i for i, item in enumerate(path.parts) if item == step_marker]
    if (
        len(job_indices) != 1
        or len(step_indices) != 1
        or job_indices[0] >= step_indices[0]
    ):
        raise PilotHarnessInvocationCoordinatorError(
            "verified gate does not identify one exact job and step root"
        )
    return (
        PurePosixPath(*path.parts[: job_indices[0] + 1]).as_posix(),
        PurePosixPath(*path.parts[: step_indices[0] + 1]).as_posix(),
    )


def _stop(
    operations: PilotHarnessInvocationCoordinatorOperations[Handle],
    session: PilotHarnessCollectorSession[Handle],
) -> None:
    try:
        stop_pilot_harness_all_collectors(session, operations.stop_collector)
    except Exception as exc:
        raise PilotHarnessInvocationCoordinatorError(
            "failed to stop collector after invocation coordination"
        ) from exc


def _failed(
    disposition: PilotHarnessInvocationCoordinationDisposition,
    failure_code: str,
    session: PilotHarnessCollectorSession[Handle],
    operations: PilotHarnessInvocationCoordinatorOperations[Handle],
    *,
    ready: ApptainerInvocationBarrierRecord | None = None,
    qualification: PilotApptainerInvocationQualification | None = None,
    evidence_sha256: str | None = None,
) -> PilotHarnessInvocationCoordinationResult[Handle]:
    _stop(operations, session)
    return PilotHarnessInvocationCoordinationResult(
        disposition,
        None,
        ready,
        None,
        qualification,
        evidence_sha256,
        failure_code,
    )


def coordinate_pilot_harness_apptainer_invocation(
    deployment: PilotHarnessDeploymentPlan,
    invocation: PilotApptainerInvocationPlan,
    coordinated: PilotHarnessStepCoordinationResult[Handle],
    *,
    operations: PilotHarnessInvocationCoordinatorOperations[Handle],
) -> PilotHarnessInvocationCoordinationResult[Handle]:
    """Release a witness only after independent qualification is durably sealed."""

    if not isinstance(deployment, PilotHarnessDeploymentPlan):
        raise TypeError("deployment must be a PilotHarnessDeploymentPlan")
    if not isinstance(invocation, PilotApptainerInvocationPlan):
        raise TypeError("invocation must be a PilotApptainerInvocationPlan")
    if not isinstance(coordinated, PilotHarnessStepCoordinationResult):
        raise TypeError("coordinated must be a PilotHarnessStepCoordinationResult")
    session = coordinated.collector_session
    step_ready = coordinated.step_ready
    gate = coordinated.gate_process_capture
    if (
        invocation.run_id != deployment.run_id
        or invocation.nonce != deployment.nonce
        or coordinated.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or session is None
        or step_ready is None
        or gate is None
        or step_ready.subject.step_id is None
    ):
        raise PilotHarnessInvocationCoordinatorError(
            "invocation does not follow one owned released step"
        )
    job_root, step_root = _roots(
        step_ready.subject.cgroup_path,
        step_ready.subject.job_id,
        step_ready.subject.step_id,
    )
    try:
        ensure_pilot_harness_all_collectors_alive(
            session, operations.ensure_collector_alive
        )
        ready = operations.wait_ready(deployment, invocation)
    except TimeoutError:
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.TIMED_OUT,
            "invocation-ready-timeout",
            session,
            operations,
        )
    except Exception:
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.FAILED,
            "invocation-ready-observation-failed",
            session,
            operations,
        )
    if (
        ready.record_type is not ApptainerInvocationBarrierRecordType.READY
        or ready.run_id != invocation.run_id
        or ready.nonce != invocation.nonce
        or ready.invocation_ordinal != invocation.invocation_ordinal
        or ready.sif_sha256 != invocation.sif_sha256
        or ready.command_argv_sha256 != invocation.command_argv_sha256
    ):
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.FAILED,
            "invocation-ready-binding-mismatch",
            session,
            operations,
            ready=ready,
        )
    try:
        discovery = operations.discover_witness(
            deployment, step_root, invocation
        )
        candidate = PilotApptainerInvocationCandidate(
            deployment.run_id,
            deployment.cluster_name,
            step_ready.subject.job_id,
            step_ready.subject.step_id,
            step_ready.subject.node_name,
            invocation.invocation_ordinal,
            invocation.sif_sha256,
            invocation.command_argv_sha256,
            invocation.witness_sha256,
            job_root,
            step_root,
            gate.snapshot,
            discovery.witness.snapshot,
        )
        qualification = qualify_apptainer_invocation(candidate)
        evidence_sha256 = operations.seal_evidence(
            deployment,
            invocation,
            coordinated,
            ready,
            discovery,
            candidate,
            qualification,
        )
        if not isinstance(evidence_sha256, str) or not _SHA256.fullmatch(
            evidence_sha256
        ):
            raise PilotHarnessInvocationCoordinatorError(
                "invocation evidence digest is invalid"
            )
    except Exception:
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.FAILED,
            "invocation-qualification-or-evidence-failed",
            session,
            operations,
            ready=ready,
        )
    if qualification.disposition is PilotApptainerInvocationDisposition.REJECTED:
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.REJECTED,
            "invocation-rejected",
            session,
            operations,
            ready=ready,
            qualification=qualification,
            evidence_sha256=evidence_sha256,
        )
    try:
        ensure_pilot_harness_all_collectors_alive(
            session, operations.ensure_collector_alive
        )
        release = operations.publish_release(
            deployment,
            invocation,
            qualification,
            deployment.expected_submitter_uid,
        )
    except Exception:
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.FAILED,
            "invocation-release-failed",
            session,
            operations,
            ready=ready,
            qualification=qualification,
            evidence_sha256=evidence_sha256,
        )
    if (
        release.record_type is not ApptainerInvocationBarrierRecordType.RELEASE
        or release.run_id != invocation.run_id
        or release.nonce != invocation.nonce
        or release.invocation_ordinal != invocation.invocation_ordinal
        or release.sif_sha256 != invocation.sif_sha256
        or release.command_argv_sha256 != invocation.command_argv_sha256
        or release.invocation_identity != qualification.invocation_identity
    ):
        return _failed(
            PilotHarnessInvocationCoordinationDisposition.FAILED,
            "invocation-release-binding-mismatch",
            session,
            operations,
            ready=ready,
            qualification=qualification,
            evidence_sha256=evidence_sha256,
        )
    return PilotHarnessInvocationCoordinationResult(
        PilotHarnessInvocationCoordinationDisposition.RELEASED,
        session,
        ready,
        release,
        qualification,
        evidence_sha256,
        None,
    )
