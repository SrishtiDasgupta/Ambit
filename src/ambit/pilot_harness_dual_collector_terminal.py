"""Manifest binding process and filesystem terminal evidence as one decision."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)


SCHEMA_V01 = "ambit.pilot-harness-dual-collector-terminal/v0.1"
FILENAME = "collector-terminal-set.json"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotHarnessDualCollectorTerminalError(RuntimeError):
    """Raised when the two terminal packages cannot be bound exactly."""


@dataclass(frozen=True)
class PilotHarnessDualCollectorTerminalBinding:
    process_terminal_sha256: str
    filesystem_terminal_sha256: str
    sha256: str


def _payload(
    plan: PilotHarnessDeploymentPlan,
    process_terminal_sha256: str,
    filesystem_terminal_sha256: str,
) -> bytes:
    for value in (process_terminal_sha256, filesystem_terminal_sha256):
        if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
            raise PilotHarnessDualCollectorTerminalError(
                "collector terminal digest is invalid"
            )
    return (
        json.dumps(
            {
                "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
                "filesystem_terminal_sha256": filesystem_terminal_sha256,
                "process_terminal_sha256": process_terminal_sha256,
                "run_id": plan.run_id,
                "schema_version": SCHEMA_V01,
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def materialize_pilot_harness_dual_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    process_terminal_sha256: str,
    filesystem_terminal_sha256: str,
) -> str:
    """Publish one immutable digest over both terminal package digests."""

    payload = _payload(
        plan,
        process_terminal_sha256,
        filesystem_terminal_sha256,
    )
    destination = plan.evidence_root / FILENAME
    partial = destination.parent / f".{FILENAME}.{uuid.uuid4().hex}.partial"
    descriptor = os.open(
        partial,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(partial, destination)
        partial.unlink()
    except BaseException as exc:
        partial.unlink(missing_ok=True)
        raise PilotHarnessDualCollectorTerminalError(
            "cannot publish dual collector terminal binding"
        ) from exc
    verified = verify_pilot_harness_dual_collector_terminal(plan)
    expected = hashlib.sha256(payload).hexdigest()
    if verified.sha256 != expected:
        raise PilotHarnessDualCollectorTerminalError(
            "dual collector terminal binding did not reload exactly"
        )
    return expected


def verify_pilot_harness_dual_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    expected_sha256: str | None = None,
) -> PilotHarnessDualCollectorTerminalBinding:
    """Read one stable canonical binding and verify its plan identity."""

    path = plan.evidence_root / FILENAME
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o400
            or before.st_uid != os.geteuid()
            or before.st_size <= 0
            or before.st_size > 16_384
        ):
            raise OSError("unsafe")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(16_385)
            after = os.fstat(stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or len(payload) != before.st_size
        ):
            raise OSError("changed")
        data = json.loads(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessDualCollectorTerminalError(
            "dual collector terminal binding is unsafe"
        ) from exc
    if not isinstance(data, dict) or set(data) != {
        "deployment_plan_sha256",
        "filesystem_terminal_sha256",
        "process_terminal_sha256",
        "run_id",
        "schema_version",
    }:
        raise PilotHarnessDualCollectorTerminalError(
            "dual collector terminal fields are not exact"
        )
    canonical = _payload(
        plan,
        data["process_terminal_sha256"],
        data["filesystem_terminal_sha256"],
    )
    digest = hashlib.sha256(payload).hexdigest()
    if (
        data["schema_version"] != SCHEMA_V01
        or data["run_id"] != plan.run_id
        or data["deployment_plan_sha256"]
        != pilot_harness_deployment_plan_sha256(plan)
        or payload != canonical
        or (expected_sha256 is not None and digest != expected_sha256)
    ):
        raise PilotHarnessDualCollectorTerminalError(
            "dual collector terminal binding is inconsistent"
        )
    return PilotHarnessDualCollectorTerminalBinding(
        data["process_terminal_sha256"],
        data["filesystem_terminal_sha256"],
        digest,
    )
