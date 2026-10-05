"""Pure evaluation of administrator-harness host preflight observations."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import Path

from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)


_BOOT_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessPreflightValidationError(ValueError):
    """Raised when a preflight observation is structurally invalid."""


class PilotHarnessPathKind(str, enum.Enum):
    REGULAR = "regular"
    DIRECTORY = "directory"
    MISSING = "missing"
    SYMLINK = "symlink"
    OTHER = "other"


class PilotHarnessPreflightDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"


class PilotHarnessClusterProbeStatus(str, enum.Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed-out"
    SKIPPED_UNSAFE = "skipped-unsafe"


class PilotHarnessPreflightFailureCode(str, enum.Enum):
    PLAN_MISMATCH = "plan-mismatch"
    NOT_ROOT = "not-root"
    NODE_NOT_ELIGIBLE = "node-not-eligible"
    CLUSTER_PROBE_UNAVAILABLE = "cluster-probe-unavailable"
    CLUSTER_MISMATCH = "cluster-mismatch"
    CGROUP_V2_UNAVAILABLE = "cgroup-v2-unavailable"
    KERNEL_BTF_UNSAFE = "kernel-btf-unsafe"
    BATCH_PLAN_UNSAFE = "batch-plan-unsafe"
    BATCH_PLAN_MISMATCH = "batch-plan-mismatch"
    COORDINATION_ROOT_UNSAFE = "coordination-root-unsafe"
    EVIDENCE_ROOT_EXISTS = "evidence-root-exists"
    EVIDENCE_PARENT_UNSAFE = "evidence-parent-unsafe"
    ARTIFACT_UNSAFE = "artifact-unsafe"
    ARTIFACT_MISMATCH = "artifact-mismatch"


def _uid(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PilotHarnessPreflightValidationError(
            f"{field} must be a non-negative integer"
        )


def _mode(value: object) -> None:
    if (
        value is not None
        and (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            or value > 0o777
        )
    ):
        raise PilotHarnessPreflightValidationError("mode is invalid")


@dataclass(frozen=True)
class PilotHarnessPathObservation:
    path: Path
    kind: PilotHarnessPathKind
    owner_uid: int | None
    mode: int | None
    sha256: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.path, Path) or not self.path.is_absolute():
            raise PilotHarnessPreflightValidationError("path must be absolute")
        if not isinstance(self.kind, PilotHarnessPathKind):
            raise PilotHarnessPreflightValidationError("path kind is invalid")
        if self.owner_uid is not None:
            _uid(self.owner_uid, "owner_uid")
        _mode(self.mode)
        if self.sha256 is not None and (
            not isinstance(self.sha256, str) or not _SHA256_RE.fullmatch(self.sha256)
        ):
            raise PilotHarnessPreflightValidationError("sha256 is invalid")
        if self.kind is PilotHarnessPathKind.REGULAR:
            if self.owner_uid is None or self.mode is None or self.sha256 is None:
                raise PilotHarnessPreflightValidationError(
                    "regular-file observations require owner, mode, and digest"
                )
        elif self.kind is PilotHarnessPathKind.DIRECTORY:
            if self.owner_uid is None or self.mode is None or self.sha256 is not None:
                raise PilotHarnessPreflightValidationError(
                    "directory observations require owner and mode only"
                )
        elif any(
            value is not None for value in (self.owner_uid, self.mode, self.sha256)
        ):
            raise PilotHarnessPreflightValidationError(
                "non-file observations cannot carry file metadata"
            )


@dataclass(frozen=True)
class PilotHarnessPreflightObservation:
    deployment_plan_sha256: str
    effective_uid: int
    node_name: str
    boot_id: str
    cluster_probe_status: PilotHarnessClusterProbeStatus
    cluster_name: str | None
    cgroup_filesystem: str
    kernel_release: str
    kernel_btf: PilotHarnessPathObservation
    batch_plan: PilotHarnessPathObservation
    coordination_root: PilotHarnessPathObservation
    evidence_root: PilotHarnessPathObservation
    evidence_parent: PilotHarnessPathObservation
    artifacts: tuple[PilotHarnessPathObservation, ...]

    def __post_init__(self) -> None:
        if not _SHA256_RE.fullmatch(self.deployment_plan_sha256):
            raise PilotHarnessPreflightValidationError(
                "deployment_plan_sha256 is invalid"
            )
        _uid(self.effective_uid, "effective_uid")
        for field, value in (
            ("node_name", self.node_name),
            ("cgroup_filesystem", self.cgroup_filesystem),
            ("kernel_release", self.kernel_release),
        ):
            if not isinstance(value, str) or not value:
                raise PilotHarnessPreflightValidationError(f"{field} is empty")
        if not isinstance(self.cluster_probe_status, PilotHarnessClusterProbeStatus):
            raise PilotHarnessPreflightValidationError(
                "cluster_probe_status is invalid"
            )
        if self.cluster_probe_status is PilotHarnessClusterProbeStatus.SUCCEEDED:
            if not isinstance(self.cluster_name, str) or not self.cluster_name:
                raise PilotHarnessPreflightValidationError(
                    "successful cluster probe requires a cluster name"
                )
        elif self.cluster_name is not None:
            raise PilotHarnessPreflightValidationError(
                "unsuccessful cluster probe cannot report a cluster name"
            )
        if not _BOOT_ID_RE.fullmatch(self.boot_id):
            raise PilotHarnessPreflightValidationError("boot_id is invalid")
        paths = (
            self.kernel_btf,
            self.batch_plan,
            self.coordination_root,
            self.evidence_root,
            self.evidence_parent,
        )
        if any(not isinstance(item, PilotHarnessPathObservation) for item in paths):
            raise PilotHarnessPreflightValidationError(
                "preflight path observation is invalid"
            )
        if not isinstance(self.artifacts, tuple) or any(
            not isinstance(item, PilotHarnessPathObservation)
            for item in self.artifacts
        ):
            raise PilotHarnessPreflightValidationError(
                "artifact observations must be a tuple of path observations"
            )


@dataclass(frozen=True)
class PilotHarnessPreflightResult:
    disposition: PilotHarnessPreflightDisposition
    failure_codes: tuple[PilotHarnessPreflightFailureCode, ...]
    deployment_plan_sha256: str
    node_name: str
    boot_id: str
    kernel_release: str
    kernel_btf_sha256: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, PilotHarnessPreflightDisposition):
            raise PilotHarnessPreflightValidationError("disposition is invalid")
        if not isinstance(self.failure_codes, tuple) or any(
            not isinstance(code, PilotHarnessPreflightFailureCode)
            for code in self.failure_codes
        ):
            raise PilotHarnessPreflightValidationError("failure_codes are invalid")
        canonical = tuple(
            code for code in PilotHarnessPreflightFailureCode if code in self.failure_codes
        )
        if canonical != self.failure_codes:
            raise PilotHarnessPreflightValidationError(
                "failure_codes must be unique and in canonical order"
            )
        if (self.disposition is PilotHarnessPreflightDisposition.PASS) != (
            not self.failure_codes
        ):
            raise PilotHarnessPreflightValidationError(
                "disposition does not agree with failure_codes"
            )
        if not _SHA256_RE.fullmatch(self.deployment_plan_sha256):
            raise PilotHarnessPreflightValidationError(
                "deployment_plan_sha256 is invalid"
            )
        if not isinstance(self.node_name, str) or not self.node_name:
            raise PilotHarnessPreflightValidationError("node_name is empty")
        if not _BOOT_ID_RE.fullmatch(self.boot_id):
            raise PilotHarnessPreflightValidationError("boot_id is invalid")
        if not isinstance(self.kernel_release, str) or not self.kernel_release:
            raise PilotHarnessPreflightValidationError("kernel_release is empty")
        if self.kernel_btf_sha256 is not None and not _SHA256_RE.fullmatch(
            self.kernel_btf_sha256
        ):
            raise PilotHarnessPreflightValidationError(
                "kernel_btf_sha256 is invalid"
            )


def evaluate_pilot_harness_preflight(
    plan: PilotHarnessDeploymentPlan,
    observed: PilotHarnessPreflightObservation,
) -> PilotHarnessPreflightResult:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(observed, PilotHarnessPreflightObservation):
        raise TypeError("observed must be a PilotHarnessPreflightObservation")
    failures: list[PilotHarnessPreflightFailureCode] = []

    def fail(code: PilotHarnessPreflightFailureCode) -> None:
        if code not in failures:
            failures.append(code)

    plan_sha256 = pilot_harness_deployment_plan_sha256(plan)
    if observed.deployment_plan_sha256 != plan_sha256:
        fail(PilotHarnessPreflightFailureCode.PLAN_MISMATCH)
    if observed.effective_uid != 0:
        fail(PilotHarnessPreflightFailureCode.NOT_ROOT)
    if observed.node_name not in plan.eligible_nodes:
        fail(PilotHarnessPreflightFailureCode.NODE_NOT_ELIGIBLE)
    if observed.cluster_probe_status is not PilotHarnessClusterProbeStatus.SUCCEEDED:
        fail(PilotHarnessPreflightFailureCode.CLUSTER_PROBE_UNAVAILABLE)
    elif observed.cluster_name != plan.cluster_name:
        fail(PilotHarnessPreflightFailureCode.CLUSTER_MISMATCH)
    if observed.cgroup_filesystem != "cgroup2fs":
        fail(PilotHarnessPreflightFailureCode.CGROUP_V2_UNAVAILABLE)

    btf = observed.kernel_btf
    if not (
        btf.path == Path("/sys/kernel/btf/vmlinux")
        and btf.kind is PilotHarnessPathKind.REGULAR
        and btf.owner_uid == 0
        and btf.mode == 0o444
    ):
        fail(PilotHarnessPreflightFailureCode.KERNEL_BTF_UNSAFE)

    batch = observed.batch_plan
    if not (
        batch.path == plan.batch_plan_path
        and batch.kind is PilotHarnessPathKind.REGULAR
        and batch.owner_uid == 0
        and batch.mode == 0o400
    ):
        fail(PilotHarnessPreflightFailureCode.BATCH_PLAN_UNSAFE)
    if batch.sha256 != plan.batch_plan_sha256:
        fail(PilotHarnessPreflightFailureCode.BATCH_PLAN_MISMATCH)

    coordination = observed.coordination_root
    if not (
        coordination.path == plan.coordination_root
        and coordination.kind is PilotHarnessPathKind.DIRECTORY
        and coordination.owner_uid == plan.expected_submitter_uid
        and coordination.mode == 0o700
    ):
        fail(PilotHarnessPreflightFailureCode.COORDINATION_ROOT_UNSAFE)

    evidence = observed.evidence_root
    if not (
        evidence.path == plan.evidence_root
        and evidence.kind is PilotHarnessPathKind.MISSING
    ):
        fail(PilotHarnessPreflightFailureCode.EVIDENCE_ROOT_EXISTS)
    parent = observed.evidence_parent
    if not (
        parent.path == plan.evidence_root.parent
        and parent.kind is PilotHarnessPathKind.DIRECTORY
        and parent.owner_uid == 0
        and parent.mode == 0o700
    ):
        fail(PilotHarnessPreflightFailureCode.EVIDENCE_PARENT_UNSAFE)

    if len(observed.artifacts) != len(plan.artifacts):
        fail(PilotHarnessPreflightFailureCode.ARTIFACT_UNSAFE)
        fail(PilotHarnessPreflightFailureCode.ARTIFACT_MISMATCH)
    else:
        for expected, actual in zip(plan.artifacts, observed.artifacts):
            if not (
                actual.path == expected.path
                and actual.kind is PilotHarnessPathKind.REGULAR
                and actual.owner_uid == 0
                and actual.mode == expected.mode
            ):
                fail(PilotHarnessPreflightFailureCode.ARTIFACT_UNSAFE)
            if actual.sha256 != expected.sha256:
                fail(PilotHarnessPreflightFailureCode.ARTIFACT_MISMATCH)

    return PilotHarnessPreflightResult(
        disposition=(
            PilotHarnessPreflightDisposition.FAIL
            if failures
            else PilotHarnessPreflightDisposition.PASS
        ),
        failure_codes=tuple(failures),
        deployment_plan_sha256=plan_sha256,
        node_name=observed.node_name,
        boot_id=observed.boot_id,
        kernel_release=observed.kernel_release,
        kernel_btf_sha256=btf.sha256,
    )
