"""Source-bound filesystem channel plan for one prepared pilot run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from io import BytesIO
from dataclasses import dataclass
from pathlib import Path

from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)


PILOT_FILESYSTEM_CHANNEL_PLAN_SCHEMA_V01 = (
    "ambit.pilot-filesystem-channel-plan/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_HARNESS_COMPONENTS = {
    "abi-decoder": "src/ambit/filesystem_sensor_abi.py",
    "capture-finalizer": "src/ambit/filesystem_sensor_capture.py",
    "jsonl-codec": "src/ambit/storage/jsonl_filesystem_sensor_records.py",
}


class PilotFilesystemChannelPlanError(ValueError):
    """Raised when admitted filesystem bytes cannot enter a pilot run."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotFilesystemChannelPlanError(f"{field} is not a SHA-256 digest")


def _path(value: object, field: str) -> None:
    if (
        not isinstance(value, Path)
        or not value.is_absolute()
        or value == Path("/")
        or ".." in value.parts
    ):
        raise PilotFilesystemChannelPlanError(f"{field} is not a safe absolute path")


@dataclass(frozen=True)
class PilotFilesystemChannelPlan:
    run_id: str
    nonce: str
    deployment_plan_sha256: str
    qualification_run_id: str
    qualification_package_sha256: str
    collector_path: Path
    collector_sha256: str
    bpf_object_path: Path
    bpf_object_sha256: str
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    scope_match: str
    raw_path: Path
    terminal_path: Path
    jsonl_path: Path
    stderr_path: Path
    schema_version: str = PILOT_FILESYSTEM_CHANNEL_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise PilotFilesystemChannelPlanError("run_id is invalid")
        _digest(self.nonce, "nonce")
        _digest(self.deployment_plan_sha256, "deployment_plan_sha256")
        if not isinstance(self.qualification_run_id, str) or not self.qualification_run_id:
            raise PilotFilesystemChannelPlanError("qualification_run_id is invalid")
        _digest(self.qualification_package_sha256, "qualification_package_sha256")
        _path(self.collector_path, "collector_path")
        _digest(self.collector_sha256, "collector_sha256")
        _path(self.bpf_object_path, "bpf_object_path")
        _digest(self.bpf_object_sha256, "bpf_object_sha256")
        if self.ring_capacity_bytes != 262_144:
            raise PilotFilesystemChannelPlanError("ring_capacity_bytes is not qualified")
        if self.drain_interval_microseconds != 1_000:
            raise PilotFilesystemChannelPlanError(
                "drain_interval_microseconds is not qualified"
            )
        if self.scope_match != "target-and-descendants":
            raise PilotFilesystemChannelPlanError("scope_match is not qualified")
        paths = (self.raw_path, self.terminal_path, self.jsonl_path, self.stderr_path)
        for index, path in enumerate(paths):
            _path(path, f"evidence_path_{index}")
        if len(set(paths)) != len(paths):
            raise PilotFilesystemChannelPlanError("evidence paths must be distinct")
        if self.schema_version != PILOT_FILESYSTEM_CHANNEL_PLAN_SCHEMA_V01:
            raise PilotFilesystemChannelPlanError("schema_version is invalid")


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _stable_file(path: Path, field: str) -> bytes:
    if not path.is_absolute():
        raise PilotFilesystemChannelPlanError(f"{field} must be an absolute path")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise PilotFilesystemChannelPlanError(
            f"{field} must be a readable regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise PilotFilesystemChannelPlanError(
                f"{field} must be a regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise PilotFilesystemChannelPlanError(f"{field} changed while read")
    if not payload:
        raise PilotFilesystemChannelPlanError(f"{field} must not be empty")
    return payload


def _sha256(path: Path, field: str) -> str:
    payload = _stable_file(path, field)
    return hashlib.sha256(payload).hexdigest()


def pilot_filesystem_channel_plan_bytes(value: PilotFilesystemChannelPlan) -> bytes:
    if not isinstance(value, PilotFilesystemChannelPlan):
        raise TypeError("value must be PilotFilesystemChannelPlan")
    return _canonical(
        {
            "bpf_object_path": str(value.bpf_object_path),
            "bpf_object_sha256": value.bpf_object_sha256,
            "collector_path": str(value.collector_path),
            "collector_sha256": value.collector_sha256,
            "deployment_plan_sha256": value.deployment_plan_sha256,
            "drain_interval_microseconds": value.drain_interval_microseconds,
            "evidence": {
                "jsonl": str(value.jsonl_path),
                "raw": str(value.raw_path),
                "stderr": str(value.stderr_path),
                "terminal": str(value.terminal_path),
            },
            "nonce": value.nonce,
            "qualification_package_sha256": value.qualification_package_sha256,
            "qualification_run_id": value.qualification_run_id,
            "ring_capacity_bytes": value.ring_capacity_bytes,
            "run_id": value.run_id,
            "schema_version": value.schema_version,
            "scope_match": value.scope_match,
        }
    )


def pilot_filesystem_channel_plan_sha256(value: PilotFilesystemChannelPlan) -> str:
    return hashlib.sha256(pilot_filesystem_channel_plan_bytes(value)).hexdigest()


def decode_pilot_filesystem_channel_plan(payload: bytes) -> PilotFilesystemChannelPlan:
    """Decode exact canonical filesystem-channel plan bytes."""

    try:
        raw = json.loads(payload)
        if not isinstance(raw, dict) or set(raw) != {
            "bpf_object_path", "bpf_object_sha256", "collector_path",
            "collector_sha256", "deployment_plan_sha256",
            "drain_interval_microseconds", "evidence", "nonce",
            "qualification_package_sha256", "qualification_run_id",
            "ring_capacity_bytes", "run_id", "schema_version", "scope_match",
        }:
            raise ValueError("fields")
        evidence = raw["evidence"]
        if not isinstance(evidence, dict) or set(evidence) != {
            "jsonl", "raw", "stderr", "terminal"
        }:
            raise ValueError("evidence")
        value = PilotFilesystemChannelPlan(
            run_id=raw["run_id"], nonce=raw["nonce"],
            deployment_plan_sha256=raw["deployment_plan_sha256"],
            qualification_run_id=raw["qualification_run_id"],
            qualification_package_sha256=raw["qualification_package_sha256"],
            collector_path=Path(raw["collector_path"]),
            collector_sha256=raw["collector_sha256"],
            bpf_object_path=Path(raw["bpf_object_path"]),
            bpf_object_sha256=raw["bpf_object_sha256"],
            ring_capacity_bytes=raw["ring_capacity_bytes"],
            drain_interval_microseconds=raw["drain_interval_microseconds"],
            scope_match=raw["scope_match"], raw_path=Path(evidence["raw"]),
            terminal_path=Path(evidence["terminal"]),
            jsonl_path=Path(evidence["jsonl"]),
            stderr_path=Path(evidence["stderr"]),
            schema_version=raw["schema_version"],
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, PilotFilesystemChannelPlanError):
            raise
        raise PilotFilesystemChannelPlanError("filesystem channel plan is invalid") from exc
    if pilot_filesystem_channel_plan_bytes(value) != payload:
        raise PilotFilesystemChannelPlanError("filesystem channel plan is noncanonical")
    return value


def build_pilot_filesystem_channel_plan(
    deployment: PilotHarnessDeploymentPlan,
    *,
    binding_root: Path,
    harness_source: Path,
    collector_source: Path,
    bpf_object_source: Path,
) -> PilotFilesystemChannelPlan:
    """Bind admitted channel bytes to fixed staging and evidence paths."""

    from .filesystem_channel_bundle_adapter import load_qualified_filesystem_channel

    if not isinstance(deployment, PilotHarnessDeploymentPlan):
        raise TypeError("deployment must be PilotHarnessDeploymentPlan")
    admitted = load_qualified_filesystem_channel(binding_root=binding_root)
    implementation = json.loads(
        _stable_file(
            admitted.materialization_source.implementation_path,
            "admitted implementation manifest",
        )
    )
    components = {item["role"]: item["sha256"] for item in implementation["components"]}
    harness = next(
        item for item in deployment.artifacts
        if item.role is PilotHarnessArtifactRole.HARNESS
    )
    harness_payload = _stable_file(harness_source, "harness_source")
    if hashlib.sha256(harness_payload).hexdigest() != harness.sha256:
        raise PilotFilesystemChannelPlanError(
            "harness source disagrees with the deployment plan"
        )
    try:
        with zipfile.ZipFile(BytesIO(harness_payload)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise PilotFilesystemChannelPlanError(
                    "harness contains duplicate archive members"
                )
            for role, member in _HARNESS_COMPONENTS.items():
                payload = archive.read(member)
                if hashlib.sha256(payload).hexdigest() != components.get(role):
                    raise PilotFilesystemChannelPlanError(
                        f"harness {role} disagrees with admitted implementation"
                    )
    except (KeyError, zipfile.BadZipFile) as exc:
        raise PilotFilesystemChannelPlanError(
            "harness lacks the admitted filesystem runtime"
        ) from exc
    collector_sha256 = _sha256(collector_source, "collector_source")
    bpf_sha256 = _sha256(bpf_object_source, "bpf_object_source")
    if components.get("collector") != collector_sha256:
        raise PilotFilesystemChannelPlanError(
            "collector source disagrees with admitted implementation"
        )
    if components.get("bpf-object") != bpf_sha256:
        raise PilotFilesystemChannelPlanError(
            "BPF source disagrees with admitted implementation"
        )
    staging = harness.path.parent
    evidence = deployment.evidence_root / "filesystem-collector"
    return PilotFilesystemChannelPlan(
        run_id=deployment.run_id,
        nonce=deployment.nonce,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        qualification_run_id=admitted.qualification_run_id,
        qualification_package_sha256=_sha256(
            binding_root / "SHA256SUMS", "qualification package manifest"
        ),
        collector_path=staging / "ambit-filesystem-collector-v01",
        collector_sha256=collector_sha256,
        bpf_object_path=staging / "filesystem_open_v01.bpf.o",
        bpf_object_sha256=bpf_sha256,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        scope_match="target-and-descendants",
        raw_path=evidence / "filesystem.raw",
        terminal_path=evidence / "collector-terminal.json",
        jsonl_path=evidence / "filesystem.jsonl",
        stderr_path=evidence / "collector.stderr",
    )


def load_trusted_pilot_filesystem_channel_plan(
    source: Path,
    expected_sha256: str,
    deployment: PilotHarnessDeploymentPlan,
) -> PilotFilesystemChannelPlan:
    """Load one stable root-owned plan bound to the exact deployment."""

    if not isinstance(deployment, PilotHarnessDeploymentPlan):
        raise TypeError("deployment must be PilotHarnessDeploymentPlan")
    if not isinstance(source, Path) or not source.is_absolute():
        raise PilotFilesystemChannelPlanError(
            "filesystem channel plan path must be absolute"
        )
    _digest(expected_sha256, "expected_sha256")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = -1
    try:
        descriptor = os.open(source, flags)
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o400
            or before.st_uid != os.geteuid()
            or before.st_size <= 0
            or before.st_size > 1_048_576
        ):
            raise PilotFilesystemChannelPlanError(
                "filesystem channel plan file is unsafe"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 65_536), b""))
        after = os.fstat(descriptor)
    except PilotFilesystemChannelPlanError:
        raise
    except OSError as exc:
        raise PilotFilesystemChannelPlanError(
            "filesystem channel plan cannot be read"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if (
        (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        )
        != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise PilotFilesystemChannelPlanError(
            "filesystem channel plan changed or has the wrong digest"
        )
    value = decode_pilot_filesystem_channel_plan(payload)
    staging = next(
        item.path.parent
        for item in deployment.artifacts
        if item.role is PilotHarnessArtifactRole.HARNESS
    )
    evidence = deployment.evidence_root / "filesystem-collector"
    if (
        value.run_id != deployment.run_id
        or value.nonce != deployment.nonce
        or value.deployment_plan_sha256
        != pilot_harness_deployment_plan_sha256(deployment)
        or value.collector_path != staging / "ambit-filesystem-collector-v01"
        or value.bpf_object_path != staging / "filesystem_open_v01.bpf.o"
        or value.raw_path != evidence / "filesystem.raw"
        or value.terminal_path != evidence / "collector-terminal.json"
        or value.jsonl_path != evidence / "filesystem.jsonl"
        or value.stderr_path != evidence / "collector.stderr"
    ):
        raise PilotFilesystemChannelPlanError(
            "filesystem channel plan is not bound to this deployment"
        )
    return value


def write_pilot_filesystem_channel_plan(
    destination: Path, value: PilotFilesystemChannelPlan
) -> None:
    if not destination.is_absolute() or destination.exists() or destination.is_symlink():
        raise PilotFilesystemChannelPlanError("destination must be a new absolute path")
    payload = pilot_filesystem_channel_plan_bytes(value)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
