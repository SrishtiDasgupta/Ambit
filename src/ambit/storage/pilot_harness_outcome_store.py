"""Write-once storage for the final pilot harness outcome."""

from __future__ import annotations

import hashlib
import os
import stat
import uuid
from dataclasses import dataclass

from ..pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from ..pilot_harness_outcome import (
    PilotHarnessOutcome,
    build_pilot_harness_outcome,
    decode_pilot_harness_outcome,
    encode_pilot_harness_outcome,
)
from ..schemas.pilot_harness import PilotHarnessTransition


class PilotHarnessOutcomeStoreError(RuntimeError):
    """Raised when final outcome storage is unsafe or inconsistent."""


@dataclass(frozen=True)
class VerifiedPilotHarnessOutcome:
    outcome: PilotHarnessOutcome
    sha256: str


def materialize_pilot_harness_outcome(plan, sealed, outcome) -> str:
    expected = build_pilot_harness_outcome(plan, sealed, outcome.completed_at_utc)
    if outcome != expected:
        raise PilotHarnessOutcomeStoreError("outcome does not match sealed run")
    path = plan.evidence_root / "run-outcome.json"
    if path.exists() or path.is_symlink():
        raise PilotHarnessOutcomeStoreError("run outcome already exists")
    payload = encode_pilot_harness_outcome(outcome)
    partial = path.parent / f".run-outcome.{uuid.uuid4().hex}.partial"
    try:
        descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                             getattr(os, "O_NOFOLLOW", 0), 0o400)
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(partial, path)
        partial.unlink()
        directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except BaseException as exc:
        partial.unlink(missing_ok=True)
        if isinstance(exc, PilotHarnessOutcomeStoreError):
            raise
        raise PilotHarnessOutcomeStoreError("cannot publish run outcome") from exc
    return hashlib.sha256(payload).hexdigest()


def verify_pilot_harness_outcome(plan, sealed) -> VerifiedPilotHarnessOutcome:
    path = plan.evidence_root / "run-outcome.json"
    try:
        before = path.lstat()
        if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode)
                or stat.S_IMODE(before.st_mode) != 0o400
                or before.st_uid != os.geteuid() or not 0 < before.st_size <= 65_536):
            raise OSError("unsafe")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(65_537)
            after = os.fstat(handle.fileno())
        if ((before.st_dev, before.st_ino, before.st_size) !=
                (after.st_dev, after.st_ino, after.st_size) or len(payload) != before.st_size):
            raise OSError("changed")
        outcome = decode_pilot_harness_outcome(payload)
        if outcome != build_pilot_harness_outcome(plan, sealed, outcome.completed_at_utc):
            raise ValueError("binding")
    except (OSError, ValueError) as exc:
        raise PilotHarnessOutcomeStoreError("run outcome is unsafe or inconsistent") from exc
    return VerifiedPilotHarnessOutcome(outcome, hashlib.sha256(payload).hexdigest())
