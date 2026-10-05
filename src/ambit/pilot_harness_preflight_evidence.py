"""Typed metadata that binds raw pilot preflight probe bytes."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .pilot_harness_preflight import PilotHarnessClusterProbeStatus

if TYPE_CHECKING:
    from .pilot_harness_preflight_linux import PilotHarnessClusterProbeCapture


PILOT_HARNESS_CLUSTER_PROBE_SCHEMA_V01 = (
    "ambit.pilot-harness-cluster-probe/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class PilotHarnessClusterProbeMetadata:
    status: PilotHarnessClusterProbeStatus
    argv: tuple[str, ...]
    timeout_seconds: int
    exit_code: int | None
    stdout_relative_path: str
    stdout_size_bytes: int
    stdout_sha256: str
    stderr_relative_path: str
    stderr_size_bytes: int
    stderr_sha256: str
    schema_version: str = PILOT_HARNESS_CLUSTER_PROBE_SCHEMA_V01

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
        if self.stdout_relative_path != "cluster-probe.stdout":
            raise ValueError("stdout path is invalid")
        if self.stderr_relative_path != "cluster-probe.stderr":
            raise ValueError("stderr path is invalid")
        for value, field in (
            (self.stdout_size_bytes, "stdout_size_bytes"),
            (self.stderr_size_bytes, "stderr_size_bytes"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field} is invalid")
        for value, field in (
            (self.stdout_sha256, "stdout_sha256"),
            (self.stderr_sha256, "stderr_sha256"),
        ):
            if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
                raise ValueError(f"{field} is invalid")
        if self.schema_version != PILOT_HARNESS_CLUSTER_PROBE_SCHEMA_V01:
            raise ValueError("cluster probe schema version is invalid")
        if self.status is PilotHarnessClusterProbeStatus.SUCCEEDED:
            if self.exit_code != 0:
                raise ValueError("successful probe requires exit code zero")
        elif self.status in (
            PilotHarnessClusterProbeStatus.TIMED_OUT,
            PilotHarnessClusterProbeStatus.SKIPPED_UNSAFE,
        ) and self.exit_code is not None:
            raise ValueError("unexecuted or timed-out probe cannot have an exit code")


def build_pilot_harness_cluster_probe_metadata(
    capture: "PilotHarnessClusterProbeCapture",
) -> PilotHarnessClusterProbeMetadata:
    from .pilot_harness_preflight_linux import PilotHarnessClusterProbeCapture

    if not isinstance(capture, PilotHarnessClusterProbeCapture):
        raise TypeError("capture must be a PilotHarnessClusterProbeCapture")
    return PilotHarnessClusterProbeMetadata(
        status=capture.status,
        argv=capture.argv,
        timeout_seconds=capture.timeout_seconds,
        exit_code=capture.exit_code,
        stdout_relative_path="cluster-probe.stdout",
        stdout_size_bytes=len(capture.stdout),
        stdout_sha256=hashlib.sha256(capture.stdout).hexdigest(),
        stderr_relative_path="cluster-probe.stderr",
        stderr_size_bytes=len(capture.stderr),
        stderr_sha256=hashlib.sha256(capture.stderr).hexdigest(),
    )
