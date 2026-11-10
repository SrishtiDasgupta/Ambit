"""No-resume recovery packaging for interrupted scheduler gateway attempts."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .controller_scheduler_operation_linux import (
    _normalizer_payload,
    _read_regular,
    _write_once,
    verify_controller_scheduler_operation_package,
)
from .controller_scheduler_operation_normalizer import (
    normalize_controller_scheduler_operation,
)
from .schemas.controller_scheduler_operation import ControllerSchedulerOperation
from .schemas.controller_scheduler_operation_recovery import (
    CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01,
    ControllerSchedulerOperationRecovery,
    ControllerSchedulerOperationRecoveryDisposition,
    ControllerSchedulerOperationRecoveryPhase,
)
from .schemas.operation_records import OperationRecord
from .storage.json_controller_scheduler_operation import (
    decode_controller_scheduler_operation,
)
from .storage.json_controller_scheduler_operation_recovery import (
    decode_controller_scheduler_operation_recovery,
    encode_controller_scheduler_operation_recovery,
)
from .storage.jsonl_canonical_records import encode_canonical_record


CONTROLLER_SCHEDULER_OPERATION_RECOVERY_PROVENANCE_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation-recovery-provenance/v0.1"
)
_PROGRESSION = (
    ("request.json",),
    ("request.json", "stdout.raw"),
    ("request.json", "stdout.raw", "stderr.raw"),
    ("request.json", "stdout.raw", "stderr.raw", "observation.json"),
    (
        "request.json",
        "stdout.raw",
        "stderr.raw",
        "observation.json",
        "operation.jsonl",
    ),
    (
        "request.json",
        "stdout.raw",
        "stderr.raw",
        "observation.json",
        "operation.jsonl",
        "provenance.json",
    ),
    (
        "request.json",
        "stdout.raw",
        "stderr.raw",
        "observation.json",
        "operation.jsonl",
        "provenance.json",
        "SHA256SUMS",
    ),
)
_PHASES = tuple(ControllerSchedulerOperationRecoveryPhase)
_TOP_LEVEL = {
    "source-partial",
    "recovery.json",
    "operation.jsonl",
    "provenance.json",
    "SHA256SUMS",
}


class ControllerSchedulerOperationRecoveryError(RuntimeError):
    """Raised when partial evidence cannot be recovered without inference."""


@dataclass(frozen=True)
class ControllerSchedulerOperationRecoveryResult:
    destination: Path
    recovery: ControllerSchedulerOperationRecovery
    operation: OperationRecord
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(document: object) -> bytes:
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


def _source_payloads(root: Path) -> tuple[tuple[str, ...], dict[str, bytes], int]:
    path = Path(root)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        raise ControllerSchedulerOperationRecoveryError(
            "source partial must be an absolute real directory"
        )
    try:
        entries = {item.name for item in path.iterdir()}
    except OSError as exc:
        raise ControllerSchedulerOperationRecoveryError(
            "source partial cannot be listed"
        ) from exc
    for index, progression in enumerate(_PROGRESSION):
        if entries == set(progression):
            payloads = {
                name: _read_regular(
                    path / name,
                    f"source partial {name}",
                    allow_empty=name in {"stdout.raw", "stderr.raw"},
                )
                for name in progression
            }
            return progression, payloads, index
    raise ControllerSchedulerOperationRecoveryError(
        "source partial file progression is invalid"
    )


def _source_manifest(names: tuple[str, ...], payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in names
    ).encode("ascii")


def _tree_payloads(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ControllerSchedulerOperationRecoveryError(
                "recovery package contains a symlink"
            )
        if path.is_dir():
            continue
        if not path.is_file():
            raise ControllerSchedulerOperationRecoveryError(
                "recovery package contains an unsafe entry"
            )
        relative = path.relative_to(root).as_posix()
        if relative == "SHA256SUMS":
            continue
        result[relative] = _read_regular(
            path,
            relative,
            allow_empty=relative.endswith(("stdout.raw", "stderr.raw")),
        )
    return result


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _provenance(
    *,
    recovery: bytes,
    operation: bytes,
    source_manifest: bytes,
    normalizer: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                CONTROLLER_SCHEDULER_OPERATION_RECOVERY_PROVENANCE_SCHEMA_V01
            ),
            "recovery_schema_version": (
                CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01
            ),
            "recovery_sha256": _sha256(recovery),
            "operation_sha256": _sha256(operation),
            "source_partial_manifest_sha256": _sha256(source_manifest),
            "normalizer_sha256": _sha256(normalizer),
        }
    )


def _derive(
    *,
    source_root: Path,
    names: tuple[str, ...],
    payloads: dict[str, bytes],
    phase_index: int,
    normalizer_path: Path,
) -> tuple[ControllerSchedulerOperationRecovery, OperationRecord, bytes, bytes]:
    try:
        request = decode_controller_scheduler_operation(payloads["request.json"])
    except (TypeError, ValueError) as exc:
        raise ControllerSchedulerOperationRecoveryError(
            "source partial request is invalid"
        ) from exc
    normalizer = _normalizer_payload(Path(normalizer_path))
    confirmed = phase_index == len(_PROGRESSION) - 1
    if confirmed:
        try:
            completed = verify_controller_scheduler_operation_package(
                source_root,
                normalizer_path=normalizer_path,
            )
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            raise ControllerSchedulerOperationRecoveryError(
                "sealed unpublished source does not replay"
            ) from exc
        operation = completed.operation
    else:
        operation = normalize_controller_scheduler_operation(
            request,
            artifact_id="controller-scheduler-operation-recovery-source",
        )
    source_manifest = _source_manifest(names, payloads)
    recovery = ControllerSchedulerOperationRecovery(
        run_id=request.run_id,
        operation_id=request.operation_id,
        source_sequence=request.source_sequence,
        source_partial_manifest_sha256=_sha256(source_manifest),
        source_file_names=names,
        phase=_PHASES[phase_index],
        disposition=(
            ControllerSchedulerOperationRecoveryDisposition.COMPLETED_UNPUBLISHED
            if confirmed
            else ControllerSchedulerOperationRecoveryDisposition.INTERRUPTED_UNKNOWN
        ),
        recovered_operation_record_id=operation.envelope.record_id,
        command_completion_confirmed=confirmed,
        original_publication_completed=False,
    )
    return recovery, operation, source_manifest, normalizer


def recover_controller_scheduler_operation(
    *,
    source_partial: Path,
    destination: Path,
    normalizer_path: Path,
) -> ControllerSchedulerOperationRecoveryResult:
    """Copy and classify one partial attempt without modifying or resuming it."""

    source = Path(source_partial)
    final = Path(destination)
    staging = final.with_name(final.name + ".partial")
    if (
        not final.is_absolute()
        or final.parent.is_symlink()
        or not final.parent.is_dir()
    ):
        raise ControllerSchedulerOperationRecoveryError(
            "recovery destination parent is invalid"
        )
    if (
        final.exists()
        or final.is_symlink()
        or staging.exists()
        or staging.is_symlink()
    ):
        raise FileExistsError(
            final if final.exists() or final.is_symlink() else staging
        )
    names, source_payloads, phase_index = _source_payloads(source)
    recovery, operation, source_manifest, normalizer = _derive(
        source_root=source,
        names=names,
        payloads=source_payloads,
        phase_index=phase_index,
        normalizer_path=normalizer_path,
    )
    staging.mkdir(mode=0o700)
    copied = staging / "source-partial"
    copied.mkdir(mode=0o700)
    for name in names:
        _write_once(copied / name, source_payloads[name])
    recovery_payload = encode_controller_scheduler_operation_recovery(recovery)
    operation_payload = encode_canonical_record(operation)
    _write_once(staging / "recovery.json", recovery_payload)
    _write_once(staging / "operation.jsonl", operation_payload)
    _write_once(
        staging / "provenance.json",
        _provenance(
            recovery=recovery_payload,
            operation=operation_payload,
            source_manifest=source_manifest,
            normalizer=normalizer,
        ),
    )
    manifest = _manifest(_tree_payloads(staging))
    _write_once(staging / "SHA256SUMS", manifest, 0o400)
    verified = verify_controller_scheduler_operation_recovery(
        staging,
        normalizer_path=normalizer_path,
    )
    final_names, final_source_payloads, final_phase_index = _source_payloads(source)
    if (
        final_names != names
        or final_source_payloads != source_payloads
        or final_phase_index != phase_index
    ):
        raise ControllerSchedulerOperationRecoveryError(
            "source partial changed during recovery"
        )
    directory_descriptor = os.open(staging, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory_descriptor)
    finally:
        os.close(directory_descriptor)
    os.rename(staging, final)
    parent_descriptor = os.open(final.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(parent_descriptor)
    finally:
        os.close(parent_descriptor)
    return ControllerSchedulerOperationRecoveryResult(
        destination=final,
        recovery=verified.recovery,
        operation=verified.operation,
        manifest_sha256=verified.manifest_sha256,
    )


def verify_controller_scheduler_operation_recovery(
    directory: Path,
    *,
    normalizer_path: Path,
) -> ControllerSchedulerOperationRecoveryResult:
    """Replay one recovery package from its copied partial source."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ControllerSchedulerOperationRecoveryError(
            "recovery package root is unsafe"
        )
    try:
        top = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise ControllerSchedulerOperationRecoveryError(
            "recovery package cannot be listed"
        ) from exc
    if top != _TOP_LEVEL or not (root / "source-partial").is_dir():
        raise ControllerSchedulerOperationRecoveryError(
            "recovery package file set is invalid"
        )
    tree = _tree_payloads(root)
    manifest = _read_regular(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(tree):
        raise ControllerSchedulerOperationRecoveryError(
            "recovery package checksum manifest disagrees"
        )
    source = root / "source-partial"
    names, source_payloads, phase_index = _source_payloads(source)
    expected, operation, source_manifest, normalizer = _derive(
        source_root=source,
        names=names,
        payloads=source_payloads,
        phase_index=phase_index,
        normalizer_path=normalizer_path,
    )
    recovery_payload = _read_regular(root / "recovery.json", "recovery")
    try:
        observed = decode_controller_scheduler_operation_recovery(recovery_payload)
    except (TypeError, ValueError) as exc:
        raise ControllerSchedulerOperationRecoveryError(
            "recovery record does not replay"
        ) from exc
    operation_payload = encode_canonical_record(operation)
    if (
        observed != expected
        or _read_regular(root / "operation.jsonl", "operation")
        != operation_payload
        or _read_regular(root / "provenance.json", "provenance")
        != _provenance(
            recovery=recovery_payload,
            operation=operation_payload,
            source_manifest=source_manifest,
            normalizer=normalizer,
        )
    ):
        raise ControllerSchedulerOperationRecoveryError(
            "recovery package semantic replay failed"
        )
    return ControllerSchedulerOperationRecoveryResult(
        destination=root,
        recovery=observed,
        operation=operation,
        manifest_sha256=_sha256(manifest),
    )
