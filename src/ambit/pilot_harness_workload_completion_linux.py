"""Linux and Slurm capture for the deterministic pilot completion decision."""

from __future__ import annotations

import os
import socket
import stat
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .pilot_csv_summary import validate_pilot_csv_summary
from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from .pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionResult,
    evaluate_pilot_harness_workload_completion,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_csv_summary import PilotCsvSummaryValidationResult
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .schemas.slurm_normalized_snapshot import SlurmNormalizedSnapshot
from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from .slurm_snapshot_collector import (
    SlurmCommandRunner,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
    SlurmCommandResult,
)
from .slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
from .storage.json_slurm_normalization import read_slurm_normalized_snapshot


class PilotHarnessWorkloadCompletionLinuxError(RuntimeError):
    """Raised when final accounting cannot be captured safely."""


@dataclass(frozen=True)
class PilotHarnessLinuxWorkloadCompletionCapture:
    raw_snapshot_directory: Path
    normalization_directory: Path
    accounting: SlurmNormalizedSnapshot
    task_validation: PilotCsvSummaryValidationResult
    result: PilotHarnessWorkloadCompletionResult
    captured_at_utc: datetime


def _artifact(
    plan: PilotHarnessDeploymentPlan, role: PilotHarnessArtifactRole
) -> Path:
    matches = [item.path for item in plan.artifacts if item.role is role]
    if len(matches) != 1:
        raise PilotHarnessWorkloadCompletionLinuxError(
            f"deployment plan lacks exactly one {role.value} binding"
        )
    return matches[0]


def _make_private(path: Path) -> None:
    try:
        path.mkdir(mode=0o700)
        os.chmod(path, 0o700)
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionLinuxError(
            f"completion evidence root already exists or cannot be created: {path}"
        ) from exc
    metadata = path.lstat()
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
    ):
        raise PilotHarnessWorkloadCompletionLinuxError(
            f"completion evidence root is unsafe: {path}"
        )


def _require_release_chain(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
) -> None:
    if (
        step_ready.record_type is not BarrierRecordType.STEP_READY
        or workload_release.record_type is not BarrierRecordType.WORKLOAD_RELEASE
        or workload_release.subject != step_ready.subject
        or workload_release.workload_binding is None
        or released.phase is not PilotHarnessPhase.WORKLOAD_RELEASED
        or not (
            plan.run_id
            == step_ready.run_id
            == workload_release.run_id
            == released.run_id
        )
        or not (
            plan.nonce
            == step_ready.nonce
            == workload_release.nonce
            == released.nonce
        )
        or released.job_id != step_ready.subject.job_id
        or released.step_id != step_ready.subject.step_id
        or released.node_name != step_ready.subject.node_name
        or released.verified_job_uid != plan.expected_submitter_uid
    ):
        raise PilotHarnessWorkloadCompletionLinuxError(
            "completion capture does not follow the released workload"
        )


def _freeze_capture(directory: Path) -> None:
    try:
        paths = tuple(path for path in directory.rglob("*") if path.is_file())
        for path in paths:
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                raise OSError("captured path is not a regular file")
            os.chmod(path, 0o400)
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionLinuxError(
            f"cannot freeze completion attempt: {directory}"
        ) from exc


def _collect_at_root(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
    source_root: Path,
    *,
    input_path: Path,
    output_path: Path,
    slurm_version: str,
    collector_host: str,
    runner: SlurmCommandRunner,
    clock: Callable[[], datetime],
) -> PilotHarnessLinuxWorkloadCompletionCapture:
    _make_private(source_root)
    raw_root = source_root / "raw"
    normalized_root = source_root / "normalized"
    _make_private(raw_root)
    _make_private(normalized_root)

    request = SlurmSnapshotRequest(
        snapshot_id="final-accounting",
        run_id=plan.run_id,
        kind=SlurmSnapshotKind.FINAL_ACCOUNTING,
        cluster_name=plan.cluster_name,
        job_id=step_ready.subject.job_id,
    )
    configuration = SlurmSnapshotCollectorConfiguration(
        scontrol_path=_artifact(plan, PilotHarnessArtifactRole.SCONTROL),
        sacct_path=_artifact(plan, PilotHarnessArtifactRole.SACCT),
        slurm_version=slurm_version,
        collector_host=collector_host,
        timeout_seconds=10,
    )
    raw = collect_slurm_snapshot(
        root=raw_root,
        request=request,
        configuration=configuration,
        runner=runner,
        clock=clock,
    )
    normalized = run_slurm_snapshot_normalization(
        root=normalized_root,
        normalization_id="final-accounting-normalized",
        source_snapshot_directory=raw,
        clock=clock,
    )
    accounting = read_slurm_normalized_snapshot(normalized / "observation.json")
    task_validation = validate_pilot_csv_summary(input_path, output_path)
    result = evaluate_pilot_harness_workload_completion(
        plan,
        step_ready,
        workload_release,
        released,
        accounting,
        task_validation,
    )
    return PilotHarnessLinuxWorkloadCompletionCapture(
        raw,
        normalized,
        accounting,
        task_validation,
        result,
        clock(),
    )


def _validate_inputs(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
) -> None:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(step_ready, PilotBarrierRecord):
        raise TypeError("step_ready must be a PilotBarrierRecord")
    if not isinstance(workload_release, PilotBarrierRecord):
        raise TypeError("workload_release must be a PilotBarrierRecord")
    if not isinstance(released, PilotHarnessTransition):
        raise TypeError("released must be a PilotHarnessTransition")
    _require_release_chain(plan, step_ready, workload_release, released)


def collect_pilot_harness_linux_workload_completion(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
    *,
    input_path: Path,
    output_path: Path,
    slurm_version: str,
    collector_host: str,
    runner: SlurmCommandRunner,
    clock: Callable[[], datetime],
) -> PilotHarnessLinuxWorkloadCompletionCapture:
    """Capture one exact final-accounting attempt and evaluate task completion."""

    _validate_inputs(plan, step_ready, workload_release, released)
    return _collect_at_root(
        plan,
        step_ready,
        workload_release,
        released,
        plan.evidence_root / "workload-completion",
        input_path=input_path,
        output_path=output_path,
        slurm_version=slurm_version,
        collector_host=collector_host,
        runner=runner,
        clock=clock,
    )


def collect_pilot_harness_linux_workload_completion_with_retry(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
    *,
    input_path: Path,
    output_path: Path,
    slurm_version: str,
    collector_host: str,
    runner: SlurmCommandRunner,
    clock: Callable[[], datetime],
    max_attempts: int,
    retry_interval_seconds: float,
    sleeper: Callable[[float], None] = time.sleep,
) -> PilotHarnessLinuxWorkloadCompletionCapture:
    """Retry lagging final accounting while preserving every exact attempt."""

    _validate_inputs(plan, step_ready, workload_release, released)
    if (
        isinstance(max_attempts, bool)
        or not isinstance(max_attempts, int)
        or not 1 <= max_attempts <= 100
    ):
        raise PilotHarnessWorkloadCompletionLinuxError(
            "max_attempts must be between 1 and 100"
        )
    if (
        isinstance(retry_interval_seconds, bool)
        or not isinstance(retry_interval_seconds, (int, float))
        or not 0 <= retry_interval_seconds <= 60
    ):
        raise PilotHarnessWorkloadCompletionLinuxError(
            "retry_interval_seconds must be between 0 and 60"
        )
    attempts_root = plan.evidence_root / "workload-completion-attempts"
    _make_private(attempts_root)
    latest: PilotHarnessLinuxWorkloadCompletionCapture | None = None
    for ordinal in range(1, max_attempts + 1):
        attempt_root = attempts_root / f"attempt-{ordinal:06d}"
        latest = _collect_at_root(
            plan,
            step_ready,
            workload_release,
            released,
            attempt_root,
            input_path=input_path,
            output_path=output_path,
            slurm_version=slurm_version,
            collector_host=collector_host,
            runner=runner,
            clock=clock,
        )
        _freeze_capture(attempt_root)
        if (
            latest.result.disposition
            is PilotHarnessWorkloadCompletionDisposition.VERIFIED
        ):
            return latest
        if ordinal < max_attempts:
            sleeper(float(retry_interval_seconds))
    assert latest is not None
    return latest


class DefaultPilotHarnessWorkloadCompletionOperations:
    """Capture delayed Slurm accounting while retaining the live collector."""

    def __init__(self, *, collector_operations=None, max_attempts: int = 10,
                 retry_interval_seconds: float = 1.0) -> None:
        from .pilot_harness_collector_linux import DefaultPilotHarnessCollectorActivationOperations
        from .pilot_harness_step_coordinator_linux import DefaultPilotHarnessCollectorLiveness

        self._collector_operations = collector_operations or DefaultPilotHarnessCollectorActivationOperations()
        self._liveness = DefaultPilotHarnessCollectorLiveness()
        self._max_attempts = max_attempts
        self._retry_interval_seconds = retry_interval_seconds

    def ensure_collector_alive(self, handle) -> None:
        if (handle.process.poll() is not None
                or self._liveness.process_start_ticks(handle.pid) != handle.process_start_ticks
                or self._liveness.process_affinity(handle.pid) != handle.actual_affinity):
            raise PilotHarnessWorkloadCompletionLinuxError("collector identity or liveness changed")

    @staticmethod
    def _runner(argv: tuple[str, ...], timeout_seconds: int) -> SlurmCommandResult:
        try:
            completed = subprocess.run(argv, stdin=subprocess.DEVNULL,
                                       capture_output=True, check=False,
                                       timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            from .slurm_snapshot_collector import SlurmCommandTimedOut
            raise SlurmCommandTimedOut(exc.stdout or b"", exc.stderr or b"") from exc
        return SlurmCommandResult(completed.returncode, completed.stdout, completed.stderr)

    def capture(self, plan, step_ready, workload_release, released):
        from .pilot_harness_workload_plan import read_pilot_harness_workload_files
        files = read_pilot_harness_workload_files(plan)
        sacct = _artifact(plan, PilotHarnessArtifactRole.SACCT)
        version = self._runner((str(sacct), "--version"), 10)
        if version.returncode != 0:
            raise PilotHarnessWorkloadCompletionLinuxError("cannot identify Slurm version")
        slurm_version = version.stdout.decode("utf-8").strip()
        if not slurm_version:
            raise PilotHarnessWorkloadCompletionLinuxError("Slurm version is empty")
        return collect_pilot_harness_linux_workload_completion_with_retry(
            plan, step_ready, workload_release, released,
            input_path=files.input_path, output_path=files.output_path,
            slurm_version=slurm_version, collector_host=socket.gethostname(),
            runner=self._runner, clock=self.clock, max_attempts=self._max_attempts,
            retry_interval_seconds=self._retry_interval_seconds,
        )

    def seal(self, plan, step_ready, workload_release, released, capture) -> str:
        from .pilot_harness_workload_plan import read_pilot_harness_workload_files
        from .storage.pilot_harness_workload_completion_evidence_store import (
            materialize_pilot_harness_workload_completion_evidence,
            verify_pilot_harness_workload_completion_evidence,
        )
        files = read_pilot_harness_workload_files(plan)
        digest = materialize_pilot_harness_workload_completion_evidence(
            plan, step_ready, workload_release, released, capture,
            input_path=files.input_path, output_path=files.output_path,
        )
        verified = verify_pilot_harness_workload_completion_evidence(plan)
        if verified.manifest_sha256 != digest or verified.result != capture.result:
            raise PilotHarnessWorkloadCompletionLinuxError("sealed completion did not reload exactly")
        return digest

    def stop_collector(self, handle) -> None:
        self._collector_operations.stop(handle)

    def clock(self) -> datetime:
        from datetime import timezone
        return datetime.now(timezone.utc)
