"""Verified file-level composition of one deterministic pilot graph input."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .pilot_job_graph_input import (
    PilotJobGraphInput,
    PilotJobGraphInputError,
    build_pilot_job_graph_input,
)
from .storage.json_pilot_job_graph_input import write_pilot_job_graph_input
from .storage.json_pilot_process_parent_reconciliation import (
    PilotProcessParentReconciliationDecodeError,
    read_pilot_process_parent_reconciliation,
)
from .storage.json_pilot_task_process_projection import (
    PilotTaskProcessProjectionDecodeError,
    read_pilot_task_process_projection,
)


class PilotJobGraphInputRunError(RuntimeError):
    """Raised when a sealed derivation cannot produce a graph input."""


@dataclass(frozen=True)
class PilotJobGraphInputRun:
    output_path: Path
    graph_input: PilotJobGraphInput


def _regular_file(path: Path, label: str) -> bytes:
    try:
        if path.is_symlink() or not path.is_file():
            raise PilotJobGraphInputRunError(f"{label} must be a regular file")
        return path.read_bytes()
    except OSError as exc:
        raise PilotJobGraphInputRunError(f"cannot read {label}") from exc


def _declared_artifact(manifest: dict[str, object], name: str) -> tuple[str, int]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        raise PilotJobGraphInputRunError("manifest artifacts are invalid")
    matches = [x for x in artifacts if isinstance(x, dict) and x.get("name") == name]
    if len(matches) != 1:
        raise PilotJobGraphInputRunError(f"manifest does not bind {name}")
    digest, size = matches[0].get("sha256"), matches[0].get("size_bytes")
    if not isinstance(digest, str) or isinstance(size, bool) or not isinstance(size, int):
        raise PilotJobGraphInputRunError(f"manifest binding for {name} is invalid")
    return digest, size


def _verify_payload(
    manifest: dict[str, object], name: str, payload: bytes, label: str
) -> str:
    declared_digest, declared_size = _declared_artifact(manifest, name)
    observed_digest = hashlib.sha256(payload).hexdigest()
    if declared_digest != observed_digest or declared_size != len(payload):
        raise PilotJobGraphInputRunError(f"{label} artifact disagrees with manifest")
    return observed_digest


def build_pilot_job_graph_input_from_directory(
    source_directory: Path, output_path: Path
) -> PilotJobGraphInputRun:
    source = Path(source_directory)
    destination = Path(output_path)
    if destination.exists():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    manifest_payload = _regular_file(
        source / "identity-derivation-manifest.json", "identity manifest"
    )
    projection_payload = _regular_file(
        source / "task-process-projection.json", "projection"
    )
    reconciliation_payload = _regular_file(
        source / "process-parent-reconciliation.json", "parent reconciliation"
    )
    try:
        manifest = json.loads(manifest_payload)
        if not isinstance(manifest, dict):
            raise ValueError("manifest")
        projection_sha256 = _verify_payload(
            manifest,
            "task-process-projection.json",
            projection_payload,
            "projection",
        )
        reconciliation_sha256 = _verify_payload(
            manifest,
            "process-parent-reconciliation.json",
            reconciliation_payload,
            "parent reconciliation",
        )
        projection = read_pilot_task_process_projection(
            source / "task-process-projection.json"
        )
        reconciliation = read_pilot_process_parent_reconciliation(
            source / "process-parent-reconciliation.json"
        )
        graph_input = build_pilot_job_graph_input(
            manifest=manifest,
            manifest_sha256=hashlib.sha256(manifest_payload).hexdigest(),
            projection=projection,
            projection_sha256=projection_sha256,
            reconciliation=reconciliation,
            reconciliation_sha256=reconciliation_sha256,
        )
    except (
        json.JSONDecodeError,
        ValueError,
        PilotJobGraphInputError,
        PilotTaskProcessProjectionDecodeError,
        PilotProcessParentReconciliationDecodeError,
    ) as exc:
        if isinstance(exc, PilotJobGraphInputRunError):
            raise
        raise PilotJobGraphInputRunError(
            "derived identity artifacts cannot produce a graph input"
        ) from exc
    write_pilot_job_graph_input(destination, graph_input)
    return PilotJobGraphInputRun(destination, graph_input)
