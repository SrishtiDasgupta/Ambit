"""Atomic, source-bound package for reconstructed production workflow state."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.state_change_records import StateChangeRecord
from .schemas.workflow_state import (
    WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01,
    WorkflowStateTimeline,
)
from .storage.json_workflow_state import (
    decode_workflow_state_timeline,
    encode_workflow_state_timeline,
)
from .storage.jsonl_canonical_records import (
    decode_canonical_record_line,
    encode_canonical_record,
)
from .workflow_state_reconstruction import (
    WorkflowStateReconstructionError,
    reconstruct_workflow_state,
)


WORKFLOW_STATE_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.workflow-state-package-provenance/v0.1"
)
_PAYLOAD_NAMES = (
    "state-records.jsonl",
    "workflow-state-provenance.json",
    "workflow-state-timeline.json",
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class WorkflowStatePackageError(ValueError):
    """Raised when a workflow-state package cannot be proven exact."""


@dataclass(frozen=True)
class WorkflowStatePackage:
    directory: Path
    timeline: WorkflowStateTimeline


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_reconstructor(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.workflow_state_reconstruction",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise WorkflowStatePackageError(
            "reconstructor source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise WorkflowStatePackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise WorkflowStatePackageError(f"{field} must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise WorkflowStatePackageError(f"{field} changed while read")
    return b"".join(chunks)


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _canonical_json(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _state_records(payload: bytes, run_id: str) -> tuple[StateChangeRecord, ...]:
    if not payload or not payload.endswith(b"\n"):
        raise WorkflowStatePackageError("state source is empty or unterminated")
    records: list[StateChangeRecord] = []
    previous_id: str | None = None
    try:
        for line in payload.splitlines(keepends=True):
            record = decode_canonical_record_line(line)
            if not isinstance(record, StateChangeRecord):
                raise WorkflowStatePackageError(
                    "state source contains a non-state-change record"
                )
            if encode_canonical_record(record) != line:
                raise WorkflowStatePackageError("state source is noncanonical")
            if record.envelope.run_id != run_id:
                raise WorkflowStatePackageError("state source run identity disagrees")
            record_id = record.envelope.record_id
            if previous_id is not None and record_id <= previous_id:
                raise WorkflowStatePackageError(
                    "state source record order is noncanonical"
                )
            previous_id = record_id
            records.append(record)
    except WorkflowStatePackageError:
        raise
    except (TypeError, ValueError) as exc:
        raise WorkflowStatePackageError("state source is invalid") from exc
    if not records:
        raise WorkflowStatePackageError("state source contains no records")
    return tuple(records)


def _provenance(
    *,
    run_id: str,
    clock_domain_id: str,
    source_payload: bytes,
    record_count: int,
    reconstructor_payload: bytes,
    timeline_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": WORKFLOW_STATE_PACKAGE_PROVENANCE_SCHEMA_V01,
            "run_id": run_id,
            "clock_domain_id": clock_domain_id,
            "source_stream_name": "state-records.jsonl",
            "source_stream_sha256": _sha256(source_payload),
            "source_stream_size_bytes": len(source_payload),
            "source_record_count": record_count,
            "reconstruction_version": WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01,
            "reconstructor_sha256": _sha256(reconstructor_payload),
            "timeline_sha256": _sha256(timeline_payload),
        }
    )


def _provenance_values(payload: bytes) -> dict[str, object]:
    expected = {
        "schema_version",
        "run_id",
        "clock_domain_id",
        "source_stream_name",
        "source_stream_sha256",
        "source_stream_size_bytes",
        "source_record_count",
        "reconstruction_version",
        "reconstructor_sha256",
        "timeline_sha256",
    }
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkflowStatePackageError("package provenance is invalid") from exc
    if (
        not isinstance(document, dict)
        or set(document) != expected
        or _canonical_json(document) != payload
        or document["schema_version"]
        != WORKFLOW_STATE_PACKAGE_PROVENANCE_SCHEMA_V01
        or document["source_stream_name"] != "state-records.jsonl"
        or document["reconstruction_version"]
        != WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01
    ):
        raise WorkflowStatePackageError("package provenance is invalid")
    return document


def _reconstruct(
    records: tuple[StateChangeRecord, ...], clock_domain_id: str
) -> WorkflowStateTimeline:
    try:
        return reconstruct_workflow_state(
            records, clock_domain_id=clock_domain_id
        )
    except (TypeError, ValueError, WorkflowStateReconstructionError) as exc:
        raise WorkflowStatePackageError(
            "workflow-state reconstruction failed"
        ) from exc


def materialize_workflow_state_package(
    *,
    source_stream: Path,
    expected_source_sha256: str,
    destination: Path,
    run_id: str,
    clock_domain_id: str,
    reconstructor_path: Path,
) -> WorkflowStatePackage:
    """Publish exact source, derived timeline, identity, then checksum manifest."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise WorkflowStatePackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise WorkflowStatePackageError("destination parent must be a real directory")
    if (
        not isinstance(expected_source_sha256, str)
        or _SHA256.fullmatch(expected_source_sha256) is None
    ):
        raise WorkflowStatePackageError("expected source digest is invalid")
    source_payload = _regular_bytes(Path(source_stream), "state source")
    if _sha256(source_payload) != expected_source_sha256:
        raise WorkflowStatePackageError("state source digest disagrees")
    implementation_payload = _regular_bytes(
        Path(reconstructor_path), "reconstructor implementation"
    )
    _bound_reconstructor(implementation_payload)
    records = _state_records(source_payload, run_id)
    try:
        timeline = _reconstruct(records, clock_domain_id)
        timeline_payload = encode_workflow_state_timeline(timeline)
        provenance_payload = _provenance(
            run_id=run_id,
            clock_domain_id=clock_domain_id,
            source_payload=source_payload,
            record_count=len(records),
            reconstructor_payload=implementation_payload,
            timeline_payload=timeline_payload,
        )
        payloads = {
            "state-records.jsonl": source_payload,
            "workflow-state-provenance.json": provenance_payload,
            "workflow-state-timeline.json": timeline_payload,
        }
        partial.mkdir(mode=0o700)
        for name in _PAYLOAD_NAMES:
            _write_once(partial / name, payloads[name])
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        directory_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return WorkflowStatePackage(output, timeline)


def verify_workflow_state_package(
    *, directory: Path, reconstructor_path: Path
) -> WorkflowStatePackage:
    """Replay the exact packaged source with the independently supplied implementation."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise WorkflowStatePackageError("package root must be an absolute real directory")
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise WorkflowStatePackageError("package cannot be listed") from exc
    if names != set(_PAYLOAD_NAMES) | {"SHA256SUMS"}:
        raise WorkflowStatePackageError("package file set is invalid")
    payloads = {name: _regular_bytes(root / name, name) for name in _PAYLOAD_NAMES}
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise WorkflowStatePackageError("package checksum manifest disagrees")
    provenance = _provenance_values(payloads["workflow-state-provenance.json"])
    run_id = provenance["run_id"]
    clock_domain_id = provenance["clock_domain_id"]
    if not isinstance(run_id, str) or not isinstance(clock_domain_id, str):
        raise WorkflowStatePackageError("package provenance identity is invalid")
    source_payload = payloads["state-records.jsonl"]
    implementation_payload = _regular_bytes(
        Path(reconstructor_path), "reconstructor implementation"
    )
    _bound_reconstructor(implementation_payload)
    records = _state_records(source_payload, run_id)
    try:
        observed = decode_workflow_state_timeline(
            payloads["workflow-state-timeline.json"]
        )
        expected = _reconstruct(records, clock_domain_id)
    except (TypeError, ValueError) as exc:
        raise WorkflowStatePackageError("packaged timeline replay failed") from exc
    expected_timeline_payload = encode_workflow_state_timeline(expected)
    expected_provenance = _provenance(
        run_id=run_id,
        clock_domain_id=clock_domain_id,
        source_payload=source_payload,
        record_count=len(records),
        reconstructor_payload=implementation_payload,
        timeline_payload=expected_timeline_payload,
    )
    if (
        observed != expected
        or payloads["workflow-state-timeline.json"] != expected_timeline_payload
        or payloads["workflow-state-provenance.json"] != expected_provenance
    ):
        raise WorkflowStatePackageError(
            "workflow-state package disagrees with exact source and implementation"
        )
    return WorkflowStatePackage(root, observed)
