"""Read-only Linux observation boundary for pilot harness preflight."""

from __future__ import annotations

import hashlib
import os
import re
import socket
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPathObservation,
    PilotHarnessPreflightObservation,
    PilotHarnessPreflightResult,
    evaluate_pilot_harness_preflight,
)
from .storage.json_pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlanDecodeError,
    decode_pilot_harness_deployment_plan,
)


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CLUSTER_RE = re.compile(r"^ClusterName\s*=\s*([A-Za-z0-9][A-Za-z0-9._-]{0,127})$")
_CLUSTER_PROBE_TIMEOUT_SECONDS = 10
_MAX_PLAN_BYTES = 1_048_576
_MAX_OBSERVED_FILE_BYTES = 268_435_456


class PilotHarnessLinuxPreflightError(RuntimeError):
    """Raised when no trustworthy deployment plan can be established."""


@dataclass(frozen=True)
class PilotHarnessClusterProbeCapture:
    status: PilotHarnessClusterProbeStatus
    argv: tuple[str, ...]
    timeout_seconds: int
    exit_code: int | None
    stdout: bytes
    stderr: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.status, PilotHarnessClusterProbeStatus):
            raise ValueError("cluster probe status is invalid")
        if (
            not isinstance(self.argv, tuple)
            or not self.argv
            or any(not isinstance(value, str) or not value for value in self.argv)
        ):
            raise ValueError("cluster probe argv is invalid")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, int)
            or self.timeout_seconds <= 0
        ):
            raise ValueError("cluster probe timeout is invalid")
        if self.exit_code is not None and (
            isinstance(self.exit_code, bool) or not isinstance(self.exit_code, int)
        ):
            raise ValueError("cluster probe exit code is invalid")
        if not isinstance(self.stdout, bytes) or not isinstance(self.stderr, bytes):
            raise ValueError("cluster probe output must be bytes")
        if self.status is PilotHarnessClusterProbeStatus.SUCCEEDED:
            if self.exit_code != 0:
                raise ValueError("successful cluster probe requires exit code zero")
        elif self.status in (
            PilotHarnessClusterProbeStatus.TIMED_OUT,
            PilotHarnessClusterProbeStatus.SKIPPED_UNSAFE,
        ) and self.exit_code is not None:
            raise ValueError("unexecuted or timed-out probe cannot have an exit code")


@dataclass(frozen=True)
class PilotHarnessLinuxPreflightCapture:
    plan: PilotHarnessDeploymentPlan
    deployment_plan_file: PilotHarnessPathObservation
    observation: PilotHarnessPreflightObservation
    cluster_probe: PilotHarnessClusterProbeCapture
    result: PilotHarnessPreflightResult


class PilotHarnessLinuxPreflightSystem(Protocol):
    def read_deployment_plan(
        self, path: Path
    ) -> tuple[bytes, PilotHarnessPathObservation]: ...

    def effective_uid(self) -> int: ...

    def node_name(self) -> str: ...

    def boot_id(self) -> str: ...

    def kernel_release(self) -> str: ...

    def cgroup_filesystem(self) -> str: ...

    def inspect_path(self, path: Path) -> PilotHarnessPathObservation: ...

    def run_cluster_probe(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> PilotHarnessClusterProbeCapture: ...


def _unavailable(path: Path, kind: PilotHarnessPathKind) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=kind,
        owner_uid=None,
        mode=None,
        sha256=None,
    )


def _metadata(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except OSError:
        return None


def _regular_bytes(path: Path, maximum: int) -> tuple[bytes, PilotHarnessPathObservation]:
    before = _metadata(path)
    if before is None:
        return b"", _unavailable(path, PilotHarnessPathKind.MISSING)
    if stat.S_ISLNK(before.st_mode):
        return b"", _unavailable(path, PilotHarnessPathKind.SYMLINK)
    if not stat.S_ISREG(before.st_mode) or before.st_size <= 0 or before.st_size > maximum:
        return b"", _unavailable(path, PilotHarnessPathKind.OTHER)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            os.close(descriptor)
            return b"", _unavailable(path, PilotHarnessPathKind.OTHER)
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(maximum + 1)
            after = os.fstat(handle.fileno())
    except OSError:
        return b"", _unavailable(path, PilotHarnessPathKind.OTHER)
    if (
        len(payload) != before.st_size
        or len(payload) > maximum
        or (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
    ):
        return b"", _unavailable(path, PilotHarnessPathKind.OTHER)
    return payload, PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.REGULAR,
        owner_uid=before.st_uid,
        mode=stat.S_IMODE(before.st_mode),
        sha256=hashlib.sha256(payload).hexdigest(),
    )


class DefaultPilotHarnessLinuxPreflightSystem:
    """Production implementation using only read-only Linux operations."""

    def read_deployment_plan(
        self, path: Path
    ) -> tuple[bytes, PilotHarnessPathObservation]:
        return _regular_bytes(path, _MAX_PLAN_BYTES)

    def effective_uid(self) -> int:
        return os.geteuid()

    def node_name(self) -> str:
        return socket.gethostname()

    def boot_id(self) -> str:
        return Path("/proc/sys/kernel/random/boot_id").read_text(
            encoding="ascii"
        ).strip()

    def kernel_release(self) -> str:
        return os.uname().release

    def cgroup_filesystem(self) -> str:
        mountinfo = Path("/proc/self/mountinfo").read_text(encoding="utf-8")
        for line in mountinfo.splitlines():
            before, separator, after = line.partition(" - ")
            fields = before.split()
            if separator and len(fields) >= 5 and fields[4] == "/sys/fs/cgroup":
                filesystem = after.split(maxsplit=1)[0]
                return "cgroup2fs" if filesystem == "cgroup2" else filesystem
        return "unavailable"

    def inspect_path(self, path: Path) -> PilotHarnessPathObservation:
        metadata = _metadata(path)
        if metadata is None:
            return _unavailable(path, PilotHarnessPathKind.MISSING)
        if stat.S_ISLNK(metadata.st_mode):
            return _unavailable(path, PilotHarnessPathKind.SYMLINK)
        if stat.S_ISDIR(metadata.st_mode):
            return PilotHarnessPathObservation(
                path=path,
                kind=PilotHarnessPathKind.DIRECTORY,
                owner_uid=metadata.st_uid,
                mode=stat.S_IMODE(metadata.st_mode),
                sha256=None,
            )
        if stat.S_ISREG(metadata.st_mode):
            _, observed = _regular_bytes(path, _MAX_OBSERVED_FILE_BYTES)
            return observed
        return _unavailable(path, PilotHarnessPathKind.OTHER)

    def run_cluster_probe(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> PilotHarnessClusterProbeCapture:
        try:
            completed = subprocess.run(
                argv,
                check=False,
                capture_output=True,
                env={"LC_ALL": "C", "LANG": "C"},
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout if isinstance(exc.stdout, bytes) else b""
            stderr = exc.stderr if isinstance(exc.stderr, bytes) else b""
            return PilotHarnessClusterProbeCapture(
                status=PilotHarnessClusterProbeStatus.TIMED_OUT,
                argv=argv,
                timeout_seconds=timeout_seconds,
                exit_code=None,
                stdout=stdout,
                stderr=stderr,
            )
        except OSError as exc:
            return PilotHarnessClusterProbeCapture(
                status=PilotHarnessClusterProbeStatus.FAILED,
                argv=argv,
                timeout_seconds=timeout_seconds,
                exit_code=None,
                stdout=b"",
                stderr=str(exc).encode("utf-8", errors="replace"),
            )
        return PilotHarnessClusterProbeCapture(
            status=(
                PilotHarnessClusterProbeStatus.SUCCEEDED
                if completed.returncode == 0
                else PilotHarnessClusterProbeStatus.FAILED
            ),
            argv=argv,
            timeout_seconds=timeout_seconds,
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )


def _cluster_name(capture: PilotHarnessClusterProbeCapture) -> str | None:
    if capture.status is not PilotHarnessClusterProbeStatus.SUCCEEDED:
        return None
    try:
        lines = capture.stdout.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    matches = [matched.group(1) for line in lines if (matched := _CLUSTER_RE.fullmatch(line))]
    return matches[0] if len(matches) == 1 else None


def _safe_artifact(
    actual: PilotHarnessPathObservation,
    expected_path: Path,
    expected_mode: int,
    expected_sha256: str,
) -> bool:
    return (
        actual.path == expected_path
        and actual.kind is PilotHarnessPathKind.REGULAR
        and actual.owner_uid == 0
        and actual.mode == expected_mode
        and actual.sha256 == expected_sha256
    )


def _load_trusted_pilot_harness_deployment_plan(
    deployment_plan_path: Path,
    expected_deployment_plan_sha256: str,
    *,
    system: PilotHarnessLinuxPreflightSystem | None = None,
) -> tuple[PilotHarnessDeploymentPlan, PilotHarnessPathObservation]:

    if not isinstance(deployment_plan_path, Path) or not deployment_plan_path.is_absolute():
        raise PilotHarnessLinuxPreflightError(
            "deployment plan path must be absolute"
        )
    if (
        not isinstance(expected_deployment_plan_sha256, str)
        or not _SHA256_RE.fullmatch(expected_deployment_plan_sha256)
    ):
        raise PilotHarnessLinuxPreflightError("deployment plan digest is invalid")
    source = system or DefaultPilotHarnessLinuxPreflightSystem()
    plan_bytes, plan_file = source.read_deployment_plan(deployment_plan_path)
    if not (
        plan_file.path == deployment_plan_path
        and plan_file.kind is PilotHarnessPathKind.REGULAR
        and plan_file.owner_uid == 0
        and plan_file.mode == 0o400
        and plan_file.sha256 == expected_deployment_plan_sha256
    ):
        raise PilotHarnessLinuxPreflightError("deployment plan file is untrusted")
    try:
        plan = decode_pilot_harness_deployment_plan(plan_bytes)
    except PilotHarnessDeploymentPlanDecodeError as exc:
        raise PilotHarnessLinuxPreflightError(
            "deployment plan bytes are invalid"
        ) from exc
    if pilot_harness_deployment_plan_sha256(plan) != expected_deployment_plan_sha256:
        raise PilotHarnessLinuxPreflightError("deployment plan digest does not match")
    return plan, plan_file


def load_trusted_pilot_harness_deployment_plan(
    deployment_plan_path: Path,
    expected_deployment_plan_sha256: str,
    *,
    system: PilotHarnessLinuxPreflightSystem | None = None,
) -> PilotHarnessDeploymentPlan:
    """Load one root-owned, private, canonical plan bound to a separate digest."""

    plan, _ = _load_trusted_pilot_harness_deployment_plan(
        deployment_plan_path,
        expected_deployment_plan_sha256,
        system=system,
    )
    return plan


def collect_pilot_harness_linux_preflight(
    deployment_plan_path: Path,
    expected_deployment_plan_sha256: str,
    *,
    system: PilotHarnessLinuxPreflightSystem | None = None,
) -> PilotHarnessLinuxPreflightCapture:
    source = system or DefaultPilotHarnessLinuxPreflightSystem()
    plan, plan_file = _load_trusted_pilot_harness_deployment_plan(
        deployment_plan_path,
        expected_deployment_plan_sha256,
        system=source,
    )

    btf = source.inspect_path(Path("/sys/kernel/btf/vmlinux"))
    batch = source.inspect_path(plan.batch_plan_path)
    coordination = source.inspect_path(plan.coordination_root)
    evidence = source.inspect_path(plan.evidence_root)
    evidence_parent = source.inspect_path(plan.evidence_root.parent)
    artifacts = tuple(source.inspect_path(binding.path) for binding in plan.artifacts)

    scontrol_index = tuple(binding.role for binding in plan.artifacts).index(
        PilotHarnessArtifactRole.SCONTROL
    )
    expected_scontrol = plan.artifacts[scontrol_index]
    observed_scontrol = artifacts[scontrol_index]
    argv = (str(expected_scontrol.path), "show", "config")
    if _safe_artifact(
        observed_scontrol,
        expected_scontrol.path,
        expected_scontrol.mode,
        expected_scontrol.sha256,
    ):
        cluster_probe = source.run_cluster_probe(
            argv, _CLUSTER_PROBE_TIMEOUT_SECONDS
        )
    else:
        cluster_probe = PilotHarnessClusterProbeCapture(
            status=PilotHarnessClusterProbeStatus.SKIPPED_UNSAFE,
            argv=argv,
            timeout_seconds=_CLUSTER_PROBE_TIMEOUT_SECONDS,
            exit_code=None,
            stdout=b"",
            stderr=b"",
        )
    cluster_name = _cluster_name(cluster_probe)
    if (
        cluster_probe.status is PilotHarnessClusterProbeStatus.SUCCEEDED
        and cluster_name is None
    ):
        cluster_probe = PilotHarnessClusterProbeCapture(
            status=PilotHarnessClusterProbeStatus.FAILED,
            argv=cluster_probe.argv,
            timeout_seconds=cluster_probe.timeout_seconds,
            exit_code=cluster_probe.exit_code,
            stdout=cluster_probe.stdout,
            stderr=cluster_probe.stderr,
        )

    observation = PilotHarnessPreflightObservation(
        deployment_plan_sha256=expected_deployment_plan_sha256,
        effective_uid=source.effective_uid(),
        node_name=source.node_name(),
        boot_id=source.boot_id(),
        cluster_probe_status=cluster_probe.status,
        cluster_name=cluster_name,
        cgroup_filesystem=source.cgroup_filesystem(),
        kernel_release=source.kernel_release(),
        kernel_btf=btf,
        batch_plan=batch,
        coordination_root=coordination,
        evidence_root=evidence,
        evidence_parent=evidence_parent,
        artifacts=artifacts,
    )
    result = evaluate_pilot_harness_preflight(plan, observation)
    return PilotHarnessLinuxPreflightCapture(
        plan=plan,
        deployment_plan_file=plan_file,
        observation=observation,
        cluster_probe=cluster_probe,
        result=result,
    )
