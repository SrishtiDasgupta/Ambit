"""Portable verification of a harvested pilot harness transition journal.

The live journal store additionally enforces root ownership and runtime modes.  A
harvested copy cannot retain that trust property on every analysis host, so this
module verifies the properties that must survive transport: exact topology,
canonical records, the complete state/hash chain, and binding to the sealed
pilot outcome.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .pilot_harness_journal import (
    PilotHarnessJournalError,
    validate_pilot_harness_journal,
)
from .pilot_harness_outcome import PilotHarnessOutcome
from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
)
from .storage.json_pilot_harness import (
    PilotHarnessTransitionDecodeError,
    decode_pilot_harness_transition,
    encode_pilot_harness_transition,
)


_FINAL_RE = re.compile(r"^(?P<sequence>[0-9]{6})-(?P<phase>[a-z-]+)\.json$")
_MAX_TRANSITION_BYTES = 65_536


class PilotPortableJournalError(ValueError):
    """Raised when a harvested journal is unsafe, incomplete, or inconsistent."""


@dataclass(frozen=True)
class VerifiedPilotPortableJournal:
    """The exact verified chain and the digests that bind its terminal records."""

    records: tuple[PilotHarnessTransition, ...]
    collector_sealed_transition_sha256: str
    completed_transition_sha256: str


def _read_regular(path: Path) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size <= 0
            or before.st_size > _MAX_TRANSITION_BYTES
        ):
            raise OSError("unsafe transition")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(_MAX_TRANSITION_BYTES + 1)
            after = os.fstat(stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or len(payload) != before.st_size
        ):
            raise OSError("transition changed")
        return payload
    except OSError as exc:
        raise PilotPortableJournalError(
            f"harvested journal contains an unsafe transition: {path}"
        ) from exc


def _entries(directory: Path) -> tuple[tuple[int, str, Path], ...]:
    try:
        metadata = directory.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError("unsafe journal directory")
        entries: list[tuple[int, str, Path]] = []
        for path in directory.iterdir():
            matched = _FINAL_RE.fullmatch(path.name)
            if matched is None:
                raise OSError("unknown journal entry")
            entries.append(
                (int(matched.group("sequence")), matched.group("phase"), path)
            )
    except OSError as exc:
        raise PilotPortableJournalError(
            "harvested journal topology is unsafe or inexact"
        ) from exc
    return tuple(sorted(entries, key=lambda item: item[0]))


def verify_pilot_portable_journal(
    pilot_evidence_root: Path,
    outcome: PilotHarnessOutcome,
    *,
    run_outcome_sha256: str,
) -> VerifiedPilotPortableJournal:
    """Verify a transported journal against its already-decoded pilot outcome."""

    if not isinstance(outcome, PilotHarnessOutcome):
        raise TypeError("outcome must be a PilotHarnessOutcome")
    if (
        not isinstance(run_outcome_sha256, str)
        or len(run_outcome_sha256) != 64
        or any(
            character not in "0123456789abcdef"
            for character in run_outcome_sha256
        )
    ):
        raise PilotPortableJournalError("run outcome digest is invalid")
    directory = Path(pilot_evidence_root) / "journal"
    entries = _entries(directory)
    if not entries:
        raise PilotPortableJournalError("harvested journal is empty")
    records: list[PilotHarnessTransition] = []
    for expected, (sequence, phase, path) in enumerate(entries, start=1):
        if sequence != expected:
            raise PilotPortableJournalError("harvested journal has a sequence gap")
        try:
            record = decode_pilot_harness_transition(_read_regular(path))
        except PilotHarnessTransitionDecodeError as exc:
            raise PilotPortableJournalError(
                "harvested journal contains a noncanonical transition"
            ) from exc
        if record.sequence_number != sequence or record.phase.value != phase:
            raise PilotPortableJournalError(
                "harvested journal filename disagrees with its transition"
            )
        records.append(record)
    try:
        terminal_phase = validate_pilot_harness_journal(records)
    except PilotHarnessJournalError as exc:
        raise PilotPortableJournalError(
            "harvested journal state or hash chain is invalid"
        ) from exc
    if terminal_phase is not PilotHarnessPhase.COMPLETED or len(records) < 2:
        raise PilotPortableJournalError(
            "harvested journal does not end in a completed transition"
        )
    sealed = records[-2]
    completed = records[-1]
    if sealed.phase is not PilotHarnessPhase.COLLECTOR_SEALED:
        raise PilotPortableJournalError(
            "completed journal is not preceded by collector-sealed"
        )
    expected_transition_schema = (
        PILOT_HARNESS_TRANSITION_SCHEMA_V02
        if outcome.schema_version.endswith("/v0.2")
        else PILOT_HARNESS_TRANSITION_SCHEMA_V01
    )
    sealed_sha256 = hashlib.sha256(
        encode_pilot_harness_transition(sealed)
    ).hexdigest()
    bindings = (
        completed.schema_version == expected_transition_schema,
        completed.run_id == outcome.run_id,
        completed.nonce == outcome.nonce,
        completed.plan_sha256 == outcome.deployment_plan_sha256,
        completed.node_name == outcome.node_name,
        completed.job_id == outcome.job_id,
        completed.step_id == outcome.step_id,
        completed.job_verification_sha256 == outcome.job_verification_sha256,
        completed.collector_context_sha256 == outcome.collector_context_sha256,
        completed.step_verification_sha256 == outcome.step_verification_sha256,
        completed.invocation_evidence_sha256 == outcome.invocation_evidence_sha256,
        completed.workload_completion_sha256 == outcome.workload_completion_sha256,
        completed.collector_terminal_sha256 == outcome.collector_terminal_sha256,
        completed.run_outcome_sha256 == run_outcome_sha256,
        sealed_sha256 == outcome.collector_sealed_transition_sha256,
    )
    if not all(bindings):
        raise PilotPortableJournalError(
            "harvested journal is not exactly bound to the pilot outcome"
        )
    return VerifiedPilotPortableJournal(
        tuple(records),
        sealed_sha256,
        hashlib.sha256(encode_pilot_harness_transition(completed)).hexdigest(),
    )
