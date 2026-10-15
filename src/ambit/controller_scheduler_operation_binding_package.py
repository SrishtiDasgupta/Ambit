"""Atomic package for cross-source controller scheduler-operation bindings."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .controller_scheduler_operation_binding import (
    ControllerSchedulerOperationBindingResult,
    bind_controller_scheduler_operation,
    derive_controller_scheduler_authority_bindings,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .slurm_channel_capture_run import (
    SlurmChannelCaptureRunError,
    build_slurm_channel_outcome,
)
from .schemas.controller_scheduler_operation_binding import (
    ControllerSchedulerOperationBinding,
)
from .schemas.operation_records import OperationRecord
from .storage.json_controller_scheduler_operation import (
    decode_controller_scheduler_operation,
    encode_controller_scheduler_operation,
)
from .storage.json_controller_scheduler_operation_binding import (
    decode_controller_scheduler_operation_binding,
    encode_controller_scheduler_operation_binding,
)
from .storage.json_authority_operation_binding_support import (
    encode_authority_operation_binding_support_set,
)
from .storage.json_authority_operation_bindings import (
    encode_authority_operation_binding_set,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
)
from .storage.json_slurm_reconciliation import (
    decode_slurm_reconciliation_result,
    decode_slurm_reconciliation_run_report,
    encode_slurm_reconciliation_result,
    encode_slurm_reconciliation_run_report,
)
from .storage.jsonl_canonical_records import (
    decode_canonical_record_line,
    encode_canonical_record,
)


CONTROLLER_SCHEDULER_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.controller-scheduler-operation-binding-package-provenance/v0.1"
)
_FILES = {
    "binding.json",
    "operation.jsonl",
    "authority-operation-bindings.json",
    "authority-operation-binding-support.json",
    "provenance.json",
    "source/observation.json",
    "source/operation.jsonl",
    "source/gateway-SHA256SUMS",
    "source/controller-task-process-projection.json",
    "source/slurm-reconciliation.json",
    "source/slurm-reconciliation-report.json",
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ControllerSchedulerOperationBindingPackageError(ValueError):
    """Raised when a binding package cannot be established by replay."""


@dataclass(frozen=True)
class ControllerSchedulerOperationBindingPackage:
    directory: Path
    binding: ControllerSchedulerOperationBinding
    operation: OperationRecord
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_bytes(path: Path, field: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_FILE_BYTES
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ControllerSchedulerOperationBindingPackageError(
            f"{field} must be a nonempty bounded regular non-symlink file"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ControllerSchedulerOperationBindingPackageError(
            f"{field} changed while read"
        )
    return payload


def _write_once(path: Path, payload: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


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


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _require_gateway_manifest(sources: dict[str, bytes]) -> None:
    try:
        lines = sources["gateway_manifest"].decode("ascii").splitlines()
        entries = {
            name: digest
            for digest, separator, name in (
                line.partition("  ") for line in lines
            )
            if separator
        }
    except (UnicodeDecodeError, ValueError) as exc:
        raise ControllerSchedulerOperationBindingPackageError(
            "gateway manifest is invalid"
        ) from exc
    expected = {
        "observation.json": _sha256(sources["observation"]),
        "operation.jsonl": _sha256(sources["operation"]),
    }
    if any(entries.get(name) != digest for name, digest in expected.items()):
        raise ControllerSchedulerOperationBindingPackageError(
            "gateway manifest source binding disagrees"
        )


def _bound_binder(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.controller_scheduler_operation_binding",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ControllerSchedulerOperationBindingPackageError(
            "binder source disagrees with loaded implementation"
        ) from exc


def _decode_sources(payloads: dict[str, bytes]) -> ControllerSchedulerOperationBindingResult:
    try:
        _require_gateway_manifest(payloads)
        observation = decode_controller_scheduler_operation(payloads["observation"])
        if encode_controller_scheduler_operation(observation) != payloads["observation"]:
            raise ValueError("observation is noncanonical")
        operation = decode_canonical_record_line(payloads["operation"])
        if not isinstance(operation, OperationRecord) or (
            encode_canonical_record(operation) != payloads["operation"]
        ):
            raise ValueError("operation is noncanonical")
        projection = decode_pilot_task_process_projection(payloads["projection"])
        if encode_pilot_task_process_projection(projection) != payloads["projection"]:
            raise ValueError("projection is noncanonical")
        reconciliation = decode_slurm_reconciliation_result(
            payloads["reconciliation"]
        )
        if (
            encode_slurm_reconciliation_result(reconciliation)
            != payloads["reconciliation"]
        ):
            raise ValueError("reconciliation is noncanonical")
        reconciliation_report = decode_slurm_reconciliation_run_report(
            payloads["reconciliation_report"]
        )
        if (
            encode_slurm_reconciliation_run_report(reconciliation_report)
            != payloads["reconciliation_report"]
        ):
            raise ValueError("reconciliation report is noncanonical")
        if reconciliation_report.reconciliation_result_sha256 != _sha256(
            payloads["reconciliation"]
        ) or reconciliation_report.reconciliation_result_size_bytes != len(
            payloads["reconciliation"]
        ):
            raise ValueError("reconciliation report result binding disagrees")
        build_slurm_channel_outcome(reconciliation, reconciliation_report)
        return bind_controller_scheduler_operation(
            observation=observation,
            operation=operation,
            controller_projection=projection,
            slurm_reconciliation=reconciliation,
            source_observation_sha256=_sha256(payloads["observation"]),
            source_operation_sha256=_sha256(payloads["operation"]),
            source_gateway_manifest_sha256=_sha256(
                payloads["gateway_manifest"]
            ),
            source_controller_projection_sha256=_sha256(payloads["projection"]),
            source_slurm_reconciliation_sha256=_sha256(
                payloads["reconciliation"]
            ),
            source_slurm_reconciliation_report_sha256=_sha256(
                payloads["reconciliation_report"]
            ),
        )
    except (SlurmChannelCaptureRunError, TypeError, ValueError) as exc:
        raise ControllerSchedulerOperationBindingPackageError(
            "controller scheduler-operation source replay failed"
        ) from exc


def _provenance(
    *,
    sources: dict[str, bytes],
    binding: bytes,
    operation: bytes,
    authority_bindings: bytes,
    authority_support: bytes,
    binder: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                CONTROLLER_SCHEDULER_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "run_id": decode_controller_scheduler_operation_binding(binding).run_id,
            "source_observation_sha256": _sha256(sources["observation"]),
            "source_operation_sha256": _sha256(sources["operation"]),
            "source_gateway_manifest_sha256": _sha256(
                sources["gateway_manifest"]
            ),
            "source_controller_projection_sha256": _sha256(
                sources["projection"]
            ),
            "source_slurm_reconciliation_sha256": _sha256(
                sources["reconciliation"]
            ),
            "source_slurm_reconciliation_report_sha256": _sha256(
                sources["reconciliation_report"]
            ),
            "binding_sha256": _sha256(binding),
            "operation_sha256": _sha256(operation),
            "authority_operation_bindings_sha256": _sha256(
                authority_bindings
            ),
            "authority_operation_binding_support_sha256": _sha256(
                authority_support
            ),
            "binder_sha256": _sha256(binder),
        }
    )


def _package_payloads(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ControllerSchedulerOperationBindingPackageError(
                "binding package contains a symlink"
            )
        if path.is_dir():
            continue
        if not path.is_file():
            raise ControllerSchedulerOperationBindingPackageError(
                "binding package contains an unsafe entry"
            )
        relative = path.relative_to(root).as_posix()
        if relative != "SHA256SUMS":
            result[relative] = _regular_bytes(path, relative)
    if set(result) != _FILES:
        raise ControllerSchedulerOperationBindingPackageError(
            "binding package file set is invalid"
        )
    return result


def materialize_controller_scheduler_operation_binding_package(
    *,
    observation: Path,
    operation: Path,
    gateway_manifest: Path,
    controller_projection: Path,
    slurm_reconciliation: Path,
    slurm_reconciliation_report: Path,
    expected_observation_sha256: str,
    expected_operation_sha256: str,
    expected_gateway_manifest_sha256: str,
    expected_controller_projection_sha256: str,
    expected_slurm_reconciliation_sha256: str,
    expected_slurm_reconciliation_report_sha256: str,
    binder_path: Path,
    destination: Path,
) -> ControllerSchedulerOperationBindingPackage:
    """Copy, bind, seal, replay, and atomically publish one binding package."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute() or output.parent.is_symlink() or not output.parent.is_dir():
        raise ControllerSchedulerOperationBindingPackageError(
            "destination parent is invalid"
        )
    if output.exists() or output.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(output if output.exists() or output.is_symlink() else partial)
    sources = {
        "observation": _regular_bytes(Path(observation), "observation"),
        "operation": _regular_bytes(Path(operation), "operation"),
        "gateway_manifest": _regular_bytes(
            Path(gateway_manifest), "gateway manifest"
        ),
        "projection": _regular_bytes(Path(controller_projection), "controller projection"),
        "reconciliation": _regular_bytes(Path(slurm_reconciliation), "Slurm reconciliation"),
        "reconciliation_report": _regular_bytes(
            Path(slurm_reconciliation_report), "Slurm reconciliation report"
        ),
    }
    declared = {
        "observation": expected_observation_sha256,
        "operation": expected_operation_sha256,
        "gateway_manifest": expected_gateway_manifest_sha256,
        "projection": expected_controller_projection_sha256,
        "reconciliation": expected_slurm_reconciliation_sha256,
        "reconciliation_report": expected_slurm_reconciliation_report_sha256,
    }
    for name, payload in sources.items():
        if _sha256(payload) != declared[name]:
            raise ControllerSchedulerOperationBindingPackageError(
                f"declared {name} digest disagrees"
            )
    binder = _bound_binder(_regular_bytes(Path(binder_path), "binder"))
    derived = _decode_sources(sources)
    binding_payload = encode_controller_scheduler_operation_binding(
        derived.binding
    )
    operation_payload = encode_canonical_record(derived.operation)
    authority_bindings, authority_support = (
        derive_controller_scheduler_authority_bindings(
            result=derived,
            controller_projection=decode_pilot_task_process_projection(
                sources["projection"]
            ),
            source_operation_stream_sha256=_sha256(operation_payload),
            source_controller_projection_sha256=_sha256(
                sources["projection"]
            ),
        )
    )
    authority_bindings_payload = encode_authority_operation_binding_set(
        authority_bindings
    )
    authority_support_payload = encode_authority_operation_binding_support_set(
        authority_support
    )
    partial.mkdir(mode=0o700)
    try:
        outputs = {
            "source/observation.json": sources["observation"],
            "source/operation.jsonl": sources["operation"],
            "source/gateway-SHA256SUMS": sources["gateway_manifest"],
            "source/controller-task-process-projection.json": sources["projection"],
            "source/slurm-reconciliation.json": sources["reconciliation"],
            "source/slurm-reconciliation-report.json": sources[
                "reconciliation_report"
            ],
            "binding.json": binding_payload,
            "operation.jsonl": operation_payload,
            "authority-operation-bindings.json": authority_bindings_payload,
            "authority-operation-binding-support.json": authority_support_payload,
            "provenance.json": _provenance(
                sources=sources,
                binding=binding_payload,
                operation=operation_payload,
                authority_bindings=authority_bindings_payload,
                authority_support=authority_support_payload,
                binder=binder,
            ),
        }
        for name, payload in outputs.items():
            _write_once(partial / name, payload)
        manifest = _manifest(outputs)
        _write_once(partial / "SHA256SUMS", manifest, 0o400)
        verified = verify_controller_scheduler_operation_binding_package(
            directory=partial,
            binder_path=binder_path,
        )
        os.rename(partial, output)
        directory = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return ControllerSchedulerOperationBindingPackage(
            directory=output,
            binding=verified.binding,
            operation=verified.operation,
            manifest_sha256=verified.manifest_sha256,
        )
    except BaseException:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise


def verify_controller_scheduler_operation_binding_package(
    *,
    directory: Path,
    binder_path: Path,
) -> ControllerSchedulerOperationBindingPackage:
    """Independently reconstruct one package from its copied source bytes."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ControllerSchedulerOperationBindingPackageError(
            "binding package root is unsafe"
        )
    payloads = _package_payloads(root)
    manifest = _regular_bytes(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(payloads):
        raise ControllerSchedulerOperationBindingPackageError(
            "binding package checksum manifest disagrees"
        )
    binder = _bound_binder(_regular_bytes(Path(binder_path), "binder"))
    sources = {
        "observation": payloads["source/observation.json"],
        "operation": payloads["source/operation.jsonl"],
        "gateway_manifest": payloads["source/gateway-SHA256SUMS"],
        "projection": payloads["source/controller-task-process-projection.json"],
        "reconciliation": payloads["source/slurm-reconciliation.json"],
        "reconciliation_report": payloads[
            "source/slurm-reconciliation-report.json"
        ],
    }
    derived = _decode_sources(sources)
    binding_payload = encode_controller_scheduler_operation_binding(
        derived.binding
    )
    operation_payload = encode_canonical_record(derived.operation)
    authority_bindings, authority_support = (
        derive_controller_scheduler_authority_bindings(
            result=derived,
            controller_projection=decode_pilot_task_process_projection(
                sources["projection"]
            ),
            source_operation_stream_sha256=_sha256(operation_payload),
            source_controller_projection_sha256=_sha256(
                sources["projection"]
            ),
        )
    )
    authority_bindings_payload = encode_authority_operation_binding_set(
        authority_bindings
    )
    authority_support_payload = encode_authority_operation_binding_support_set(
        authority_support
    )
    if (
        payloads["binding.json"] != binding_payload
        or payloads["operation.jsonl"] != operation_payload
        or payloads["authority-operation-bindings.json"]
        != authority_bindings_payload
        or payloads["authority-operation-binding-support.json"]
        != authority_support_payload
        or payloads["provenance.json"]
        != _provenance(
            sources=sources,
            binding=binding_payload,
            operation=operation_payload,
            authority_bindings=authority_bindings_payload,
            authority_support=authority_support_payload,
            binder=binder,
        )
    ):
        raise ControllerSchedulerOperationBindingPackageError(
            "binding package semantic replay failed"
        )
    return ControllerSchedulerOperationBindingPackage(
        directory=root,
        binding=derived.binding,
        operation=derived.operation,
        manifest_sha256=_sha256(manifest),
    )
