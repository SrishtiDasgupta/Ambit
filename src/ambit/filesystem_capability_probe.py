"""Strict result contract for the read-only filesystem BPF capability probe."""

from __future__ import annotations

import json
from dataclasses import dataclass


FILESYSTEM_CAPABILITY_PROBE_SCHEMA_V01 = (
    "ambit.filesystem-capability-probe/v0.1"
)
FILESYSTEM_CAPABILITY_STAGE_NOT_ATTEMPTED_V01 = -125
FILESYSTEM_CAPABILITY_CANDIDATES_V01 = (
    ("ambit_probe_trace_enter_openat", "trace-enter-openat"),
    ("ambit_probe_trace_exit_openat", "trace-exit-openat"),
    ("ambit_probe_fentry_file_open_dpath", "fentry-file-open-dpath"),
    ("ambit_probe_kprobe_file_open_dpath", "kprobe-file-open-dpath"),
    ("ambit_probe_lsm_file_open_dpath", "lsm-file-open-dpath"),
    ("ambit_probe_fentry_vfs_read_dpath", "fentry-vfs-read-dpath"),
    ("ambit_probe_fentry_vfs_write_dpath", "fentry-vfs-write-dpath"),
)


class FilesystemCapabilityProbeValidationError(ValueError):
    """Raised when probe output is incomplete, contradictory, or noncanonical."""


def _status(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value > 0:
        raise FilesystemCapabilityProbeValidationError(
            f"{field} must be zero or a negative error code"
        )
    return value


@dataclass(frozen=True)
class FilesystemCapabilityProbeCandidate:
    name: str
    capability: str
    open_status: int
    program_status: int
    load_status: int
    attach_status: int
    supported: bool

    def __post_init__(self) -> None:
        if (self.name, self.capability) not in FILESYSTEM_CAPABILITY_CANDIDATES_V01:
            raise FilesystemCapabilityProbeValidationError(
                "unknown probe candidate"
            )
        statuses = tuple(
            _status(getattr(self, field), field)
            for field in (
                "open_status",
                "program_status",
                "load_status",
                "attach_status",
            )
        )
        if not isinstance(self.supported, bool):
            raise FilesystemCapabilityProbeValidationError(
                "supported must be boolean"
            )
        if self.supported and any(statuses):
            raise FilesystemCapabilityProbeValidationError(
                "supported candidate requires four successful stages"
            )
        if not self.supported and not any(statuses):
            raise FilesystemCapabilityProbeValidationError(
                "unsupported candidate requires a failed stage"
            )
        failed_index = next(
            (index for index, status in enumerate(statuses) if status != 0),
            None,
        )
        if failed_index is not None and any(
            status != FILESYSTEM_CAPABILITY_STAGE_NOT_ATTEMPTED_V01
            for status in statuses[failed_index + 1 :]
        ):
            raise FilesystemCapabilityProbeValidationError(
                "probe stage pipeline is contradictory"
            )


@dataclass(frozen=True)
class FilesystemCapabilityProbeResult:
    candidates: tuple[FilesystemCapabilityProbeCandidate, ...]
    schema_version: str = FILESYSTEM_CAPABILITY_PROBE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != FILESYSTEM_CAPABILITY_PROBE_SCHEMA_V01:
            raise FilesystemCapabilityProbeValidationError(
                "unsupported probe-result schema"
            )
        if not isinstance(self.candidates, tuple) or not all(
            isinstance(item, FilesystemCapabilityProbeCandidate)
            for item in self.candidates
        ):
            raise FilesystemCapabilityProbeValidationError(
                "probe candidates are invalid"
            )
        observed = tuple(
            (item.name, item.capability) for item in self.candidates
        )
        if observed != FILESYSTEM_CAPABILITY_CANDIDATES_V01:
            raise FilesystemCapabilityProbeValidationError(
                "probe candidate set or order disagrees with v0.1"
            )


def _candidate_data(
    value: FilesystemCapabilityProbeCandidate,
) -> dict[str, object]:
    return {
        "attach_status": value.attach_status,
        "capability": value.capability,
        "load_status": value.load_status,
        "name": value.name,
        "open_status": value.open_status,
        "program_status": value.program_status,
        "supported": value.supported,
    }


def encode_filesystem_capability_probe_result(
    value: FilesystemCapabilityProbeResult,
) -> bytes:
    if not isinstance(value, FilesystemCapabilityProbeResult):
        raise TypeError("value must be FilesystemCapabilityProbeResult")
    return (
        json.dumps(
            {
                "candidates": [_candidate_data(item) for item in value.candidates],
                "schema_version": value.schema_version,
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise FilesystemCapabilityProbeValidationError(
            f"{label} field set is invalid"
        )
    return value


def decode_filesystem_capability_probe_result(
    payload: bytes,
) -> FilesystemCapabilityProbeResult:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {"candidates", "schema_version"},
            "probe result",
        )
        if not isinstance(root["candidates"], list):
            raise FilesystemCapabilityProbeValidationError(
                "candidates must be a list"
            )
        candidates = []
        for raw in root["candidates"]:
            item = _exact(
                raw,
                {
                    "attach_status",
                    "capability",
                    "load_status",
                    "name",
                    "open_status",
                    "program_status",
                    "supported",
                },
                "candidate",
            )
            candidates.append(FilesystemCapabilityProbeCandidate(**item))
        result = FilesystemCapabilityProbeResult(
            candidates=tuple(candidates),
            schema_version=root["schema_version"],
        )
    except FilesystemCapabilityProbeValidationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise FilesystemCapabilityProbeValidationError(
            "probe result JSON is invalid"
        ) from exc
    if encode_filesystem_capability_probe_result(result) != payload:
        raise FilesystemCapabilityProbeValidationError(
            "probe result JSON is not canonical"
        )
    return result
