"""Root-side Linux operations for Apptainer invocation coordination."""

from __future__ import annotations

import os
import stat
import time
from typing import Callable, Protocol

from .pilot_apptainer_invocation import (
    PilotApptainerInvocationDisposition,
    PilotApptainerInvocationQualification,
)
from .pilot_apptainer_invocation_linux import (
    ExactWitnessProcessDiscovery,
    PILOT_APPTAINER_WITNESS_EXECUTABLE_TARGET,
    PilotApptainerInvocationLinuxSystem,
    ProcfsApptainerInvocationLinuxSystem,
    discover_exact_witness_process,
)
from .pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan
from .pilot_harness_collector_linux import (
    DefaultPilotHarnessCollectorActivationOperations,
)
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_invocation_coordinator import (
    PilotHarnessInvocationCoordinatorError,
)
from .pilot_harness_step_coordinator import PilotHarnessStepCoordinationResult
from .pilot_harness_step_coordinator_linux import (
    DefaultPilotHarnessStepCoordinatorOperations,
)
from .schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
)
from .storage.pilot_apptainer_invocation_barrier_store import (
    FILENAMES_V01,
    publish_apptainer_invocation_barrier,
    read_apptainer_invocation_barrier,
)
from .storage.pilot_harness_invocation_evidence_store import (
    materialize_pilot_harness_invocation_evidence,
    verify_pilot_harness_invocation_evidence,
)


class InvocationReleaseUidSystem(Protocol):
    def geteuid(self) -> int: ...
    def seteuid(self, value: int) -> None: ...


class DefaultInvocationReleaseUidSystem:
    def geteuid(self) -> int:
        return os.geteuid()

    def seteuid(self, value: int) -> None:
        os.seteuid(value)


class DefaultPilotHarnessInvocationCoordinatorOperations:
    """Observe, seal, and release one exact witness while collection remains live."""

    def __init__(
        self,
        *,
        invocation_system: PilotApptainerInvocationLinuxSystem | None = None,
        collector_operations: DefaultPilotHarnessCollectorActivationOperations
        | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        uid_system: InvocationReleaseUidSystem | None = None,
    ) -> None:
        self._invocation_system = (
            invocation_system or ProcfsApptainerInvocationLinuxSystem()
        )
        self._collector_operations = (
            collector_operations or DefaultPilotHarnessCollectorActivationOperations()
        )
        self._collector_lifecycle = DefaultPilotHarnessStepCoordinatorOperations(
            collector_operations=self._collector_operations,
            invocation_system=self._invocation_system,
        )
        self._monotonic = monotonic
        self._sleep = sleep
        self._uid_system = uid_system or DefaultInvocationReleaseUidSystem()

    def ensure_collector_alive(self, handle) -> None:
        self._collector_lifecycle.ensure_collector_alive(handle)

    def wait_ready(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
    ) -> ApptainerInvocationBarrierRecord:
        source = deployment.coordination_root / FILENAMES_V01[
            ApptainerInvocationBarrierRecordType.READY
        ]
        started = self._monotonic()
        deadline = started + deployment.workflow_timeout_seconds
        while True:
            try:
                source.lstat()
            except FileNotFoundError:
                pass
            else:
                return read_apptainer_invocation_barrier(
                    deployment.coordination_root,
                    expected_type=ApptainerInvocationBarrierRecordType.READY,
                    expected_run_id=invocation.run_id,
                    expected_nonce=invocation.nonce,
                    expected_invocation_ordinal=invocation.invocation_ordinal,
                )
            now = self._monotonic()
            if now >= deadline:
                raise TimeoutError("timed out waiting for invocation-ready")
            self._sleep(
                min(deployment.poll_interval_milliseconds / 1000.0, deadline - now)
            )

    def discover_witness(
        self,
        deployment: PilotHarnessDeploymentPlan,
        step_root_cgroup_path: str,
        invocation: PilotApptainerInvocationPlan,
    ) -> ExactWitnessProcessDiscovery:
        return discover_exact_witness_process(
            expected_step_cgroup_path=step_root_cgroup_path,
            expected_witness_executable_target=(
                PILOT_APPTAINER_WITNESS_EXECUTABLE_TARGET
            ),
            system=self._invocation_system,
        )

    def seal_evidence(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
        coordinated: PilotHarnessStepCoordinationResult,
        ready: ApptainerInvocationBarrierRecord,
        discovery: ExactWitnessProcessDiscovery,
        candidate,
        qualification: PilotApptainerInvocationQualification,
    ) -> str:
        gate = coordinated.gate_process_capture
        if gate is None:
            raise PilotHarnessInvocationCoordinatorError(
                "invocation evidence lacks the pre-release gate capture"
            )
        directory = materialize_pilot_harness_invocation_evidence(
            deployment,
            invocation,
            ready,
            gate,
            discovery,
            candidate,
            qualification,
        )
        verified = verify_pilot_harness_invocation_evidence(directory)
        if (
            verified.qualification_disposition != qualification.disposition.value
            or verified.invocation_identity != qualification.invocation_identity
        ):
            raise PilotHarnessInvocationCoordinatorError(
                "sealed invocation evidence did not reload exactly"
            )
        return verified.manifest_sha256

    def publish_release(
        self,
        deployment: PilotHarnessDeploymentPlan,
        invocation: PilotApptainerInvocationPlan,
        qualification: PilotApptainerInvocationQualification,
        verified_uid: int,
    ) -> ApptainerInvocationBarrierRecord:
        if (
            qualification.disposition
            is not PilotApptainerInvocationDisposition.QUALIFIED
            or qualification.invocation_identity is None
        ):
            raise PilotHarnessInvocationCoordinatorError(
                "only a qualified invocation may be released"
            )
        record = ApptainerInvocationBarrierRecord(
            ApptainerInvocationBarrierRecordType.RELEASE,
            invocation.run_id,
            invocation.nonce,
            invocation.invocation_ordinal,
            invocation.sif_sha256,
            invocation.command_argv_sha256,
            qualification.invocation_identity,
        )
        if self._uid_system.geteuid() != 0:
            raise PilotHarnessInvocationCoordinatorError(
                "invocation release publisher must begin as root"
            )
        failure: BaseException | None = None
        try:
            self._uid_system.seteuid(verified_uid)
            published = publish_apptainer_invocation_barrier(
                deployment.coordination_root, record
            )
        except BaseException as exc:
            failure = exc
            published = None
        finally:
            try:
                self._uid_system.seteuid(0)
            except BaseException as exc:
                raise PilotHarnessInvocationCoordinatorError(
                    "failed to restore root after invocation release"
                ) from exc
        if failure is not None or published is None:
            raise PilotHarnessInvocationCoordinatorError(
                "invocation release publication failed"
            ) from failure
        metadata = published.lstat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_uid != verified_uid
        ):
            raise PilotHarnessInvocationCoordinatorError(
                "invocation release ownership is invalid"
            )
        reloaded = read_apptainer_invocation_barrier(
            deployment.coordination_root,
            expected_type=ApptainerInvocationBarrierRecordType.RELEASE,
            expected_run_id=invocation.run_id,
            expected_nonce=invocation.nonce,
            expected_invocation_ordinal=invocation.invocation_ordinal,
        )
        if reloaded != record:
            raise PilotHarnessInvocationCoordinatorError(
                "invocation release did not reload exactly"
            )
        return reloaded

    def stop_collector(self, handle) -> None:
        self._collector_operations.stop(handle)
