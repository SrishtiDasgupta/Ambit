"""Pure deployment contract for the temporary pilot administrator harness."""

from __future__ import annotations

import enum
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path


PILOT_HARNESS_DEPLOYMENT_PLAN_SCHEMA_V01 = (
    "ambit.pilot-harness-deployment-plan/v0.1"
)
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,254}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_./:-]+$")


class PilotHarnessDeploymentPlanValidationError(ValueError):
    """Raised when a pilot harness deployment plan is ambiguous or unsafe."""


class PilotHarnessArtifactRole(str, enum.Enum):
    HARNESS = "harness"
    PYTHON_INTERPRETER = "python-interpreter"
    COLLECTOR = "collector"
    BPF_OBJECT = "bpf-object"
    SCONTROL = "scontrol"
    SACCT = "sacct"
    BPFTOOL = "bpftool"


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessDeploymentPlanValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _path(value: object, field: str, *, allow_root: bool = False) -> None:
    if not isinstance(value, Path):
        raise PilotHarnessDeploymentPlanValidationError(f"{field} must be a Path")
    text = value.as_posix()
    if (
        not value.is_absolute()
        or (not allow_root and value == Path("/"))
        or ".." in value.parts
        or "//" in text
        or not _SAFE_PATH_RE.fullmatch(text)
    ):
        raise PilotHarnessDeploymentPlanValidationError(
            f"{field} must be a safe absolute path"
        )


def _positive_bounded(value: object, field: str, maximum: int) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
        or value > maximum
    ):
        raise PilotHarnessDeploymentPlanValidationError(
            f"{field} must be a positive integer no greater than {maximum}"
        )


@dataclass(frozen=True)
class PilotHarnessArtifactBinding:
    role: PilotHarnessArtifactRole
    path: Path
    sha256: str
    mode: int

    def __post_init__(self) -> None:
        if not isinstance(self.role, PilotHarnessArtifactRole):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifact role must be a PilotHarnessArtifactRole"
            )
        _path(self.path, "artifact path")
        _digest(self.sha256, "artifact sha256")
        if (
            isinstance(self.mode, bool)
            or not isinstance(self.mode, int)
            or self.mode < 0
            or self.mode > 0o777
            or not self.mode & 0o400
            or self.mode & 0o022
        ):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifact mode must be owner-readable and not group/world-writable"
            )
        executable = self.role is not PilotHarnessArtifactRole.BPF_OBJECT
        if executable != bool(self.mode & 0o100):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifact mode does not match whether its role is executable"
            )


@dataclass(frozen=True)
class PilotHarnessDeploymentPlan:
    run_id: str
    nonce: str
    cluster_name: str
    expected_submitter_uid: int
    batch_plan_path: Path
    batch_plan_sha256: str
    coordination_root: Path
    evidence_root: Path
    eligible_nodes: tuple[str, ...]
    artifacts: tuple[PilotHarnessArtifactBinding, ...]
    poll_interval_milliseconds: int
    job_ready_timeout_seconds: int
    workflow_timeout_seconds: int
    schema_version: str = PILOT_HARNESS_DEPLOYMENT_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID_RE.fullmatch(self.run_id):
            raise PilotHarnessDeploymentPlanValidationError("run_id is not canonical")
        _digest(self.nonce, "nonce")
        if (
            not isinstance(self.cluster_name, str)
            or not _NAME_RE.fullmatch(self.cluster_name)
        ):
            raise PilotHarnessDeploymentPlanValidationError(
                "cluster_name is not canonical"
            )
        _positive_bounded(
            self.expected_submitter_uid,
            "expected_submitter_uid",
            4_294_967_294,
        )
        _path(self.batch_plan_path, "batch_plan_path")
        if self.batch_plan_path.suffix != ".json":
            raise PilotHarnessDeploymentPlanValidationError(
                "batch_plan_path must name a JSON file"
            )
        _digest(self.batch_plan_sha256, "batch_plan_sha256")
        _path(self.coordination_root, "coordination_root")
        _path(self.evidence_root, "evidence_root")
        if self.coordination_root == self.evidence_root:
            raise PilotHarnessDeploymentPlanValidationError(
                "coordination_root and evidence_root must be distinct"
            )
        if (
            not isinstance(self.eligible_nodes, tuple)
            or not self.eligible_nodes
            or any(
                not isinstance(node, str) or not _NODE_RE.fullmatch(node)
                for node in self.eligible_nodes
            )
            or self.eligible_nodes != tuple(sorted(set(self.eligible_nodes)))
        ):
            raise PilotHarnessDeploymentPlanValidationError(
                "eligible_nodes must be a sorted unique non-empty tuple"
            )
        if not isinstance(self.artifacts, tuple):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifacts must be a tuple"
            )
        if any(
            not isinstance(binding, PilotHarnessArtifactBinding)
            for binding in self.artifacts
        ):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifacts must contain only artifact bindings"
            )
        expected_roles = tuple(PilotHarnessArtifactRole)
        roles = tuple(binding.role for binding in self.artifacts)
        if (
            roles != expected_roles
            or len({binding.path for binding in self.artifacts}) != len(self.artifacts)
        ):
            raise PilotHarnessDeploymentPlanValidationError(
                "artifacts must contain each frozen role once in canonical order"
            )
        _positive_bounded(
            self.poll_interval_milliseconds,
            "poll_interval_milliseconds",
            60_000,
        )
        _positive_bounded(
            self.job_ready_timeout_seconds,
            "job_ready_timeout_seconds",
            86_400,
        )
        _positive_bounded(
            self.workflow_timeout_seconds,
            "workflow_timeout_seconds",
            86_400,
        )
        if self.schema_version != PILOT_HARNESS_DEPLOYMENT_PLAN_SCHEMA_V01:
            raise PilotHarnessDeploymentPlanValidationError(
                "schema_version is invalid"
            )


def _data(value: PilotHarnessDeploymentPlan) -> dict[str, object]:
    return {
        "artifacts": [
            {
                "mode": binding.mode,
                "path": str(binding.path),
                "role": binding.role.value,
                "sha256": binding.sha256,
            }
            for binding in value.artifacts
        ],
        "batch_plan_path": str(value.batch_plan_path),
        "batch_plan_sha256": value.batch_plan_sha256,
        "cluster_name": value.cluster_name,
        "coordination_root": str(value.coordination_root),
        "eligible_nodes": list(value.eligible_nodes),
        "evidence_root": str(value.evidence_root),
        "expected_submitter_uid": value.expected_submitter_uid,
        "job_ready_timeout_seconds": value.job_ready_timeout_seconds,
        "nonce": value.nonce,
        "poll_interval_milliseconds": value.poll_interval_milliseconds,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "workflow_timeout_seconds": value.workflow_timeout_seconds,
    }


def pilot_harness_deployment_plan_bytes(
    value: PilotHarnessDeploymentPlan,
) -> bytes:
    if not isinstance(value, PilotHarnessDeploymentPlan):
        raise TypeError("value must be a PilotHarnessDeploymentPlan")
    return (
        json.dumps(
            _data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def pilot_harness_deployment_plan_sha256(
    value: PilotHarnessDeploymentPlan,
) -> str:
    return hashlib.sha256(pilot_harness_deployment_plan_bytes(value)).hexdigest()
