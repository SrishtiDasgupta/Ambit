"""Verified file composition for an Apptainer invocation projection."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .pilot_apptainer_invocation_projection import (
    PilotApptainerInvocationProjection,
    PilotApptainerInvocationProjectionError,
    project_pilot_apptainer_invocation,
)
from .storage.json_pilot_apptainer_invocation_projection import (
    write_pilot_apptainer_invocation_projection,
)
from .storage.json_pilot_task_process_projection import (
    PilotTaskProcessProjectionDecodeError,
    read_pilot_task_process_projection,
)


class PilotApptainerInvocationProjectionRunError(RuntimeError):
    """Raised when sealed directories cannot produce an invocation projection."""


@dataclass(frozen=True)
class PilotApptainerInvocationProjectionRun:
    output_path: Path
    projection: PilotApptainerInvocationProjection


def _regular(path: Path, label: str) -> bytes:
    try:
        if path.is_symlink() or not path.is_file():
            raise PilotApptainerInvocationProjectionRunError(
                f"{label} must be a regular file"
            )
        return path.read_bytes()
    except OSError as exc:
        raise PilotApptainerInvocationProjectionRunError(
            f"cannot read {label}"
        ) from exc


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotApptainerInvocationProjectionRunError(
            f"{label} is not JSON"
        ) from exc
    if not isinstance(value, dict):
        raise PilotApptainerInvocationProjectionRunError(
            f"{label} must be a JSON object"
        )
    return value


def build_pilot_apptainer_invocation_projection_from_directories(
    invocation_directory: Path,
    identity_directory: Path,
    output_path: Path,
) -> PilotApptainerInvocationProjectionRun:
    invocation = Path(invocation_directory)
    identity = Path(identity_directory)
    destination = Path(output_path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    sources = {
        "manifest": _regular(invocation / "manifest.json", "invocation manifest"),
        "plan": _regular(invocation / "invocation-plan.json", "invocation plan"),
        "candidate": _regular(invocation / "candidate.json", "candidate"),
        "qualification": _regular(
            invocation / "qualification.json", "qualification"
        ),
        "projection": _regular(
            identity / "task-process-projection.json", "task/process projection"
        ),
    }
    try:
        process_projection = read_pilot_task_process_projection(
            identity / "task-process-projection.json"
        )
        projection = project_pilot_apptainer_invocation(
            manifest=_mapping(sources["manifest"], "invocation manifest"),
            manifest_sha256=hashlib.sha256(sources["manifest"]).hexdigest(),
            plan=_mapping(sources["plan"], "invocation plan"),
            plan_sha256=hashlib.sha256(sources["plan"]).hexdigest(),
            candidate=_mapping(sources["candidate"], "candidate"),
            candidate_sha256=hashlib.sha256(sources["candidate"]).hexdigest(),
            qualification=_mapping(sources["qualification"], "qualification"),
            qualification_sha256=hashlib.sha256(
                sources["qualification"]
            ).hexdigest(),
            process_projection=process_projection,
            process_projection_sha256=hashlib.sha256(
                sources["projection"]
            ).hexdigest(),
        )
    except (
        PilotApptainerInvocationProjectionError,
        PilotTaskProcessProjectionDecodeError,
    ) as exc:
        raise PilotApptainerInvocationProjectionRunError(
            "sealed evidence cannot produce an invocation projection"
        ) from exc
    write_pilot_apptainer_invocation_projection(destination, projection)
    return PilotApptainerInvocationProjectionRun(destination, projection)
