"""Acceptance semantics for production network lifecycle failure cells."""

from __future__ import annotations

import enum
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_runtime import (
    NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
)


NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.network-channel-lifecycle-qualification-result/v0.1"
)
NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.network-channel-lifecycle-qualification-provenance/v0.1"
)
NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.network-channel-lifecycle-qualification-manifest/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 268_435_456


class NetworkChannelLifecycleScenario(str, enum.Enum):
    READINESS_EXIT = "readiness-exit"
    READINESS_TIMEOUT = "readiness-timeout"
    SHUTDOWN_TIMEOUT = "shutdown-timeout"
    INVALID_EXIT = "invalid-exit"


class NetworkChannelLifecycleQualificationError(ValueError):
    """Raised when a lifecycle failure cell is not the declared failure."""


@dataclass(frozen=True)
class NetworkChannelLifecycleQualificationResult:
    scenario: NetworkChannelLifecycleScenario
    disposition: str
    failure_code: str
    failed_role: str | None
    failures: tuple[str, ...]
    schema_version: str = NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_CHANNEL_LIFECYCLE_QUALIFICATION_RESULT_SCHEMA_V01:
            raise NetworkChannelLifecycleQualificationError("result schema is invalid")
        if not isinstance(self.scenario, NetworkChannelLifecycleScenario):
            raise NetworkChannelLifecycleQualificationError("scenario is invalid")
        if self.disposition not in {"pass", "fail"}:
            raise NetworkChannelLifecycleQualificationError("disposition is invalid")
        if not isinstance(self.failure_code, str) or not self.failure_code:
            raise NetworkChannelLifecycleQualificationError("failure code is invalid")
        if self.failed_role is not None and not isinstance(self.failed_role, str):
            raise NetworkChannelLifecycleQualificationError("failed role is invalid")
        if (self.disposition == "pass") != (not self.failures):
            raise NetworkChannelLifecycleQualificationError(
                "disposition and failures disagree"
            )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelLifecycleQualificationError(
            "runtime failure evidence cannot be read"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkChannelLifecycleQualificationError(
            "runtime failure evidence changed while reading"
        )
    return payload


def _decode(payload: bytes, fields: set[str], label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelLifecycleQualificationError(f"{label} is invalid") from exc
    if not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload:
        raise NetworkChannelLifecycleQualificationError(f"{label} is invalid")
    return value


def encode_network_channel_lifecycle_qualification_result(
    value: NetworkChannelLifecycleQualificationResult,
) -> bytes:
    if not isinstance(value, NetworkChannelLifecycleQualificationResult):
        raise TypeError("value must be NetworkChannelLifecycleQualificationResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "scenario": value.scenario.value,
            "disposition": value.disposition,
            "failure_code": value.failure_code,
            "failed_role": value.failed_role,
            "failures": list(value.failures),
        }
    )


def validate_network_channel_lifecycle_failure(
    runtime_evidence: Path,
    run_id: str,
    scenario: NetworkChannelLifecycleScenario,
) -> NetworkChannelLifecycleQualificationResult:
    """Verify one runtime failure package names exactly the injected failure."""

    root = Path(runtime_evidence)
    if (
        not root.is_absolute()
        or root.is_symlink()
        or not root.is_dir()
        or not isinstance(run_id, str)
        or not run_id
        or not isinstance(scenario, NetworkChannelLifecycleScenario)
    ):
        raise NetworkChannelLifecycleQualificationError("failure inputs are invalid")
    failure_payload = _read(root / "runtime-failure.json")
    failure = _decode(
        failure_payload,
        {"schema_version", "run_id", "failure_code", "failed_role", "detail"},
        "runtime failure",
    )
    manifest_payload = _read(root / "runtime-failure-manifest.json")
    manifest = _decode(
        manifest_payload,
        {"schema_version", "run_id", "files"},
        "runtime failure manifest",
    )
    if (
        failure["schema_version"] != NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01
        or failure["run_id"] != run_id
        or manifest["schema_version"]
        != NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01
        or manifest["run_id"] != run_id
        or not isinstance(manifest["files"], list)
    ):
        raise NetworkChannelLifecycleQualificationError(
            "runtime failure binding is invalid"
        )
    bindings: dict[str, tuple[str, int]] = {}
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise NetworkChannelLifecycleQualificationError("failure manifest is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or name in bindings
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise NetworkChannelLifecycleQualificationError("failure manifest is invalid")
        bindings[name] = (digest, size)
    observed = {
        path.name
        for path in root.iterdir()
        if path.name != "runtime-failure-manifest.json" and path.is_file()
    }
    if set(bindings) != observed or "runtime-failure.json" not in bindings:
        raise NetworkChannelLifecycleQualificationError(
            "failure manifest does not cover all evidence"
        )
    for name, (digest, size) in bindings.items():
        payload = _read(root / name, allow_empty=True)
        if len(payload) != size or hashlib.sha256(payload).hexdigest() != digest:
            raise NetworkChannelLifecycleQualificationError(
                "failure evidence disagrees with manifest"
            )
    expected = {
        NetworkChannelLifecycleScenario.READINESS_EXIT: (
            "collector-readiness-failed",
            NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER.value,
            "readiness token is invalid",
        ),
        NetworkChannelLifecycleScenario.READINESS_TIMEOUT: (
            "collector-readiness-failed",
            NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER.value,
            "readiness timed out",
        ),
        NetworkChannelLifecycleScenario.SHUTDOWN_TIMEOUT: (
            "collector-shutdown-failed",
            None,
            "socket-lifecycle-transfer collector stop timed out",
        ),
        NetworkChannelLifecycleScenario.INVALID_EXIT: (
            "collector-exit-invalid",
            NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER.value,
            "exit status 73",
        ),
    }[scenario]
    failures: list[str] = []
    if failure["failure_code"] != expected[0]:
        failures.append("failure-code-mismatch")
    if failure["failed_role"] != expected[1]:
        failures.append("failed-role-mismatch")
    if not isinstance(failure["detail"], str) or expected[2] not in failure["detail"]:
        failures.append("failure-detail-mismatch")
    return NetworkChannelLifecycleQualificationResult(
        scenario,
        "pass" if not failures else "fail",
        str(failure["failure_code"]),
        failure["failed_role"] if isinstance(failure["failed_role"], str) else None,
        tuple(failures),
    )
