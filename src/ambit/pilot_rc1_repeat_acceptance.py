"""Fail-closed acceptance model for three deterministic pilot-spine repeats."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass


PILOT_RC1_REPEAT_ACCEPTANCE_SCHEMA_V01 = (
    "ambit.pilot-rc1-repeat-acceptance/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotRC1RepeatAcceptanceError(ValueError):
    """Raised when repeat inputs cannot form an acceptance campaign."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise PilotRC1RepeatAcceptanceError(f"{field} must be canonical text")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotRC1RepeatAcceptanceError(f"{field} must be a SHA-256 digest")
    return value


def _count(value: object, field: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PilotRC1RepeatAcceptanceError(f"{field} must be an integer")
    if value < (1 if positive else 0):
        raise PilotRC1RepeatAcceptanceError(f"{field} is outside its domain")
    return value


@dataclass(frozen=True)
class PilotRC1RunObservation:
    """Verified per-run facts used by the repeat acceptance decision."""

    run_id: str
    job_id: int
    nonce: str
    allocated_node: str
    completed_nodes: int
    not_allocated_nodes: int
    archive_count: int
    preservation_sha256: str
    completed_archive_sha256: str
    artifact_bindings: tuple[tuple[str, str], ...]
    task_input_sha256: str
    task_output_sha256: str
    invocation_disposition: str
    invocation_worker_binding: str
    process_disposition: str
    process_event_count: int
    filesystem_disposition: str
    filesystem_event_count: int
    filesystem_enriched_count: int
    accounting_state: str
    accounting_return_code: int
    graph_input_sha256: str
    derived_replay_identical: bool
    structural_signature: tuple[tuple[str, int], ...]
    deferred_identities: tuple[str, ...]

    def __post_init__(self) -> None:
        for field in (
            "run_id",
            "allocated_node",
            "invocation_disposition",
            "invocation_worker_binding",
            "process_disposition",
            "filesystem_disposition",
            "accounting_state",
        ):
            _text(getattr(self, field), field)
        _count(self.job_id, "job_id", positive=True)
        for field in (
            "completed_nodes",
            "not_allocated_nodes",
            "archive_count",
            "process_event_count",
            "filesystem_event_count",
            "filesystem_enriched_count",
            "accounting_return_code",
        ):
            _count(getattr(self, field), field)
        for field in (
            "nonce",
            "preservation_sha256",
            "completed_archive_sha256",
            "task_input_sha256",
            "task_output_sha256",
            "graph_input_sha256",
        ):
            _digest(getattr(self, field), field)
        if not isinstance(self.derived_replay_identical, bool):
            raise PilotRC1RepeatAcceptanceError(
                "derived_replay_identical must be boolean"
            )
        if (
            not isinstance(self.artifact_bindings, tuple)
            or not self.artifact_bindings
        ):
            raise PilotRC1RepeatAcceptanceError("artifact_bindings must not be empty")
        names: list[str] = []
        for name, digest in self.artifact_bindings:
            names.append(_text(name, "artifact role"))
            _digest(digest, "artifact digest")
        if tuple(sorted(names)) != tuple(names) or len(set(names)) != len(names):
            raise PilotRC1RepeatAcceptanceError(
                "artifact_bindings must have unique ordered roles"
            )
        if not isinstance(self.structural_signature, tuple) or not self.structural_signature:
            raise PilotRC1RepeatAcceptanceError(
                "structural_signature must not be empty"
            )
        for label, count in self.structural_signature:
            _text(label, "structural label")
            _count(count, "structural count")
        if (
            not isinstance(self.deferred_identities, tuple)
            or tuple(sorted(set(self.deferred_identities)))
            != self.deferred_identities
        ):
            raise PilotRC1RepeatAcceptanceError(
                "deferred_identities must be unique and ordered"
            )


@dataclass(frozen=True)
class PilotRC1RepeatAcceptance:
    """Canonical three-repeat result for the currently frozen pilot spine."""

    disposition: str
    failures: tuple[str, ...]
    run_ids: tuple[str, ...]
    job_ids: tuple[int, ...]
    allocated_nodes: tuple[str, ...]
    preservation_sha256s: tuple[str, ...]
    completed_archive_sha256s: tuple[str, ...]
    artifact_bindings: tuple[tuple[str, str], ...]
    task_input_sha256: str
    task_output_sha256: str
    process_event_counts: tuple[int, ...]
    filesystem_event_counts: tuple[int, ...]
    filesystem_enriched_counts: tuple[int, ...]
    graph_input_sha256s: tuple[str, ...]
    structural_signature: tuple[tuple[str, int], ...]
    deferred_identities: tuple[str, ...]
    compatibility_scope: str = "pilot-spine"
    experiment_epoch_eligible: bool = False
    schema_version: str = PILOT_RC1_REPEAT_ACCEPTANCE_SCHEMA_V01

    @property
    def repeat_count(self) -> int:
        return len(self.run_ids)


def assess_pilot_rc1_repeats(
    values: tuple[PilotRC1RunObservation, ...],
) -> PilotRC1RepeatAcceptance:
    """Assess exactly three verified observations without normalizing evidence."""

    if (
        not isinstance(values, tuple)
        or len(values) != 3
        or not all(isinstance(item, PilotRC1RunObservation) for item in values)
    ):
        raise PilotRC1RepeatAcceptanceError(
            "exactly three run observations are required"
        )
    if (
        len({item.run_id for item in values}) != 3
        or len({item.job_id for item in values}) != 3
        or len({item.nonce for item in values}) != 3
    ):
        raise PilotRC1RepeatAcceptanceError(
            "repeat run IDs, job IDs, and nonces must be unique"
        )

    failures: set[str] = set()
    for value in values:
        if (
            value.completed_nodes != 1
            or value.not_allocated_nodes != 15
            or value.archive_count != 16
        ):
            failures.add("cluster-terminal-cardinality-invalid")
        if value.invocation_disposition != "qualified":
            failures.add("invocation-not-qualified")
        if value.invocation_worker_binding != "witness-awaiting-worker-exec":
            failures.add("invocation-worker-binding-invalid")
        if value.process_disposition != "sealed" or value.process_event_count < 1:
            failures.add("process-channel-not-sealed")
        if (
            value.filesystem_disposition != "sealed"
            or value.filesystem_event_count < 1
            or value.filesystem_enriched_count < 1
        ):
            failures.add("filesystem-channel-not-sealed")
        if value.accounting_state != "COMPLETED" or value.accounting_return_code != 0:
            failures.add("slurm-accounting-not-successful")
        if not value.derived_replay_identical:
            failures.add("derived-replay-not-reproducible")

    first = values[0]
    if any(item.artifact_bindings != first.artifact_bindings for item in values[1:]):
        failures.add("artifact-binding-mismatch")
    if any(item.task_input_sha256 != first.task_input_sha256 for item in values[1:]):
        failures.add("task-input-mismatch")
    if any(item.task_output_sha256 != first.task_output_sha256 for item in values[1:]):
        failures.add("task-output-mismatch")
    if any(
        item.structural_signature != first.structural_signature
        or item.deferred_identities != first.deferred_identities
        for item in values[1:]
    ):
        failures.add("structural-classification-mismatch")

    ordered_failures = tuple(sorted(failures))
    return PilotRC1RepeatAcceptance(
        disposition="qualified" if not ordered_failures else "rejected",
        failures=ordered_failures,
        run_ids=tuple(item.run_id for item in values),
        job_ids=tuple(item.job_id for item in values),
        allocated_nodes=tuple(item.allocated_node for item in values),
        preservation_sha256s=tuple(item.preservation_sha256 for item in values),
        completed_archive_sha256s=tuple(
            item.completed_archive_sha256 for item in values
        ),
        artifact_bindings=first.artifact_bindings,
        task_input_sha256=first.task_input_sha256,
        task_output_sha256=first.task_output_sha256,
        process_event_counts=tuple(item.process_event_count for item in values),
        filesystem_event_counts=tuple(item.filesystem_event_count for item in values),
        filesystem_enriched_counts=tuple(
            item.filesystem_enriched_count for item in values
        ),
        graph_input_sha256s=tuple(item.graph_input_sha256 for item in values),
        structural_signature=first.structural_signature,
        deferred_identities=first.deferred_identities,
    )


def encode_pilot_rc1_repeat_acceptance(
    value: PilotRC1RepeatAcceptance,
) -> bytes:
    """Encode one acceptance result as canonical JSON."""

    if not isinstance(value, PilotRC1RepeatAcceptance):
        raise TypeError("value must be PilotRC1RepeatAcceptance")
    payload = {
        "schema_version": value.schema_version,
        "disposition": value.disposition,
        "failures": list(value.failures),
        "compatibility_scope": value.compatibility_scope,
        "experiment_epoch_eligible": value.experiment_epoch_eligible,
        "repeat_count": value.repeat_count,
        "run_ids": list(value.run_ids),
        "job_ids": list(value.job_ids),
        "allocated_nodes": list(value.allocated_nodes),
        "preservation_sha256s": list(value.preservation_sha256s),
        "completed_archive_sha256s": list(value.completed_archive_sha256s),
        "artifact_bindings": [
            {"role": role, "sha256": digest}
            for role, digest in value.artifact_bindings
        ],
        "task_input_sha256": value.task_input_sha256,
        "task_output_sha256": value.task_output_sha256,
        "process_event_counts": list(value.process_event_counts),
        "filesystem_event_counts": list(value.filesystem_event_counts),
        "filesystem_enriched_counts": list(value.filesystem_enriched_counts),
        "graph_input_sha256s": list(value.graph_input_sha256s),
        "structural_signature": [
            {"classification": label, "count": count}
            for label, count in value.structural_signature
        ],
        "deferred_identities": list(value.deferred_identities),
    }
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
