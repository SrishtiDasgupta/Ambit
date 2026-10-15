"""Atomic, source-bound package for production task-authority evaluation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .authority_observation_assembly_package import (
    AuthorityObservationAssemblyPackageError,
    verify_authority_observation_assembly,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.task_authority import (
    TASK_AUTHORITY_EVALUATOR_VERSION_V01,
    AuthorityBindings,
    AuthorityObservation,
    TaskAuthorityContract,
    TaskAuthorityReport,
)
from .storage.json_task_authority import (
    decode_authority_bindings,
    decode_authority_observations,
    decode_task_authority_contract,
    decode_task_authority_report,
    encode_authority_observations,
    encode_task_authority_report,
)
from .task_authority_evaluator import (
    TaskAuthorityEvaluationError,
    evaluate_task_authority_timeline,
)
from .schemas.workflow_state import WorkflowStateTimeline
from .workflow_state_package import (
    WorkflowStatePackageError,
    verify_workflow_state_package,
)


TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.task-authority-package-provenance/v0.1"
)
TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V02 = (
    "ambit.task-authority-package-provenance/v0.2"
)
TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03 = (
    "ambit.task-authority-package-provenance/v0.3"
)
_ROOT_PAYLOAD_NAMES = (
    "authority-bindings.json",
    "authority-evaluation-provenance.json",
    "authority-observations.jsonl",
    "task-authority-contract.json",
    "task-authority-report.json",
)
_WORKFLOW_PAYLOAD_NAMES = (
    "SHA256SUMS",
    "state-records.jsonl",
    "workflow-state-provenance.json",
    "workflow-state-timeline.json",
)
_ASSEMBLY_DIRECTORY = "authority-observation-assembly"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class TaskAuthorityPackageError(ValueError):
    """Raised when an authority package cannot be proven exact."""


@dataclass(frozen=True)
class TaskAuthorityPackage:
    directory: Path
    report: TaskAuthorityReport


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_implementation(payload: bytes, module_name: str, field: str) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise TaskAuthorityPackageError(
            f"{field} source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise TaskAuthorityPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise TaskAuthorityPackageError(f"{field} must be a regular file")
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
        raise TaskAuthorityPackageError(f"{field} changed while read")
    return b"".join(chunks)


def _write_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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


def _decode_inputs(
    contract_payload: bytes,
    bindings_payload: bytes,
    observations_payload: bytes,
) -> tuple[TaskAuthorityContract, AuthorityBindings, tuple[AuthorityObservation, ...]]:
    try:
        return (
            decode_task_authority_contract(contract_payload),
            decode_authority_bindings(bindings_payload),
            decode_authority_observations(observations_payload),
        )
    except (TypeError, ValueError) as exc:
        raise TaskAuthorityPackageError("authority package inputs are invalid") from exc


def _evaluate(
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
    observations: tuple[AuthorityObservation, ...],
    timeline: WorkflowStateTimeline,
) -> TaskAuthorityReport:
    try:
        return evaluate_task_authority_timeline(
            contract=contract,
            bindings=bindings,
            timeline=timeline,
            observations=observations,
        )
    except (TypeError, ValueError, TaskAuthorityEvaluationError) as exc:
        raise TaskAuthorityPackageError("authority evaluation failed") from exc


def _provenance(
    *,
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
    observations: tuple[AuthorityObservation, ...],
    contract_payload: bytes,
    bindings_payload: bytes,
    observations_payload: bytes,
    observation_source_manifest_sha256: str,
    workflow_manifest_payload: bytes,
    workflow_timeline_payload: bytes,
    evaluator_payload: bytes,
    reconstructor_payload: bytes,
    report_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03,
            "run_id": bindings.run_id,
            "task_id": contract.task_id,
            "contract_version": contract.contract_version,
            "evaluator_version": TASK_AUTHORITY_EVALUATOR_VERSION_V01,
            "contract_sha256": _sha256(contract_payload),
            "bindings_sha256": _sha256(bindings_payload),
            "observation_stream_sha256": _sha256(observations_payload),
            "observation_source_manifest_sha256": (
                observation_source_manifest_sha256
            ),
            "observation_count": len(observations),
            "workflow_state_manifest_sha256": _sha256(workflow_manifest_payload),
            "workflow_state_timeline_sha256": _sha256(workflow_timeline_payload),
            "evaluator_sha256": _sha256(evaluator_payload),
            "reconstructor_sha256": _sha256(reconstructor_payload),
            "report_sha256": _sha256(report_payload),
        }
    )


def _provenance_values(payload: bytes) -> dict[str, object]:
    fields = {
        "schema_version",
        "run_id",
        "task_id",
        "contract_version",
        "evaluator_version",
        "contract_sha256",
        "bindings_sha256",
        "observation_stream_sha256",
        "observation_source_manifest_sha256",
        "observation_count",
        "workflow_state_manifest_sha256",
        "workflow_state_timeline_sha256",
        "evaluator_sha256",
        "reconstructor_sha256",
        "report_sha256",
    }
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TaskAuthorityPackageError("authority package provenance is invalid") from exc
    if (
        not isinstance(document, dict)
        or set(document) != fields
        or _canonical_json(document) != payload
        or document["schema_version"]
        != TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03
        or document["evaluator_version"] != TASK_AUTHORITY_EVALUATOR_VERSION_V01
        or not isinstance(document["observation_source_manifest_sha256"], str)
        or _SHA256.fullmatch(document["observation_source_manifest_sha256"])
        is None
    ):
        raise TaskAuthorityPackageError("authority package provenance is invalid")
    return document


def _workflow_payloads(directory: Path) -> dict[str, bytes]:
    return {
        f"workflow-state/{name}": _regular_bytes(
            directory / name, f"workflow-state/{name}"
        )
        for name in _WORKFLOW_PAYLOAD_NAMES
    }


def _nested_payloads(directory: Path, prefix: str) -> dict[str, bytes]:
    """Snapshot one verified package tree without following special entries."""

    root = Path(directory)
    payloads: dict[str, bytes] = {}

    def visit(current: Path, relative: Path) -> None:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise TaskAuthorityPackageError(
                f"{prefix} package cannot be inspected"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise TaskAuthorityPackageError(
                f"{prefix} package contains an unsafe directory"
            )
        try:
            children = tuple(current.iterdir())
        except OSError as exc:
            raise TaskAuthorityPackageError(
                f"{prefix} package cannot be listed"
            ) from exc
        for child in children:
            child_relative = relative / child.name
            try:
                child_metadata = child.lstat()
            except OSError as exc:
                raise TaskAuthorityPackageError(
                    f"{prefix} package entry cannot be inspected"
                ) from exc
            if stat.S_ISDIR(child_metadata.st_mode) and not stat.S_ISLNK(
                child_metadata.st_mode
            ):
                visit(child, child_relative)
            elif stat.S_ISREG(child_metadata.st_mode):
                name = f"{prefix}/{child_relative.as_posix()}"
                payloads[name] = _regular_bytes(child, name)
            else:
                raise TaskAuthorityPackageError(
                    f"{prefix} package contains an unsafe entry"
                )

    visit(root, Path())
    return payloads


def materialize_task_authority_package(
    *,
    contract_path: Path,
    bindings_path: Path,
    observation_assembly_package: Path,
    expected_observations_sha256: str,
    expected_observation_assembly_manifest_sha256: str,
    workflow_state_package: Path,
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
) -> TaskAuthorityPackage:
    """Evaluate and atomically publish all exact sources and derived authority."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise TaskAuthorityPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise TaskAuthorityPackageError("destination parent must be a real directory")

    contract_payload = _regular_bytes(Path(contract_path), "authority contract")
    bindings_payload = _regular_bytes(Path(bindings_path), "authority bindings")
    try:
        source_assembly = verify_authority_observation_assembly(
            directory=Path(observation_assembly_package),
            projector_path=Path(projector_path),
            assembler_path=Path(assembler_path),
        )
    except (
        OSError,
        TypeError,
        ValueError,
        AuthorityObservationAssemblyPackageError,
    ) as exc:
        raise TaskAuthorityPackageError(
            "authority-observation assembly source package is invalid"
        ) from exc
    source_assembly_payloads = _nested_payloads(
        source_assembly.directory,
        _ASSEMBLY_DIRECTORY,
    )
    observations_payload = source_assembly_payloads[
        f"{_ASSEMBLY_DIRECTORY}/authority-observations.jsonl"
    ]
    assembly_manifest_payload = source_assembly_payloads[
        f"{_ASSEMBLY_DIRECTORY}/SHA256SUMS"
    ]
    if (
        not isinstance(expected_observations_sha256, str)
        or _SHA256.fullmatch(expected_observations_sha256) is None
        or _sha256(observations_payload) != expected_observations_sha256
    ):
        raise TaskAuthorityPackageError("authority observation stream digest disagrees")
    if (
        not isinstance(expected_observation_assembly_manifest_sha256, str)
        or _SHA256.fullmatch(expected_observation_assembly_manifest_sha256) is None
        or _sha256(assembly_manifest_payload)
        != expected_observation_assembly_manifest_sha256
    ):
        raise TaskAuthorityPackageError(
            "authority-observation assembly manifest digest disagrees"
        )
    evaluator_payload = _regular_bytes(Path(evaluator_path), "authority evaluator")
    reconstructor_payload = _regular_bytes(
        Path(reconstructor_path), "workflow-state reconstructor"
    )
    _bound_implementation(
        evaluator_payload,
        "src.ambit.task_authority_evaluator",
        "authority evaluator",
    )
    _bound_implementation(
        reconstructor_payload,
        "src.ambit.workflow_state_reconstruction",
        "workflow-state reconstructor",
    )
    try:
        workflow = verify_workflow_state_package(
            directory=Path(workflow_state_package),
            reconstructor_path=Path(reconstructor_path),
        )
    except (OSError, TypeError, ValueError, WorkflowStatePackageError) as exc:
        raise TaskAuthorityPackageError("workflow-state source package is invalid") from exc
    contract, bindings, observations = _decode_inputs(
        contract_payload, bindings_payload, observations_payload
    )
    report = _evaluate(contract, bindings, observations, workflow.timeline)
    report_payload = encode_task_authority_report(report)
    source_workflow_payloads = _workflow_payloads(workflow.directory)
    provenance_payload = _provenance(
        contract=contract,
        bindings=bindings,
        observations=observations,
        contract_payload=contract_payload,
        bindings_payload=bindings_payload,
        observations_payload=observations_payload,
        observation_source_manifest_sha256=_sha256(assembly_manifest_payload),
        workflow_manifest_payload=source_workflow_payloads["workflow-state/SHA256SUMS"],
        workflow_timeline_payload=source_workflow_payloads[
            "workflow-state/workflow-state-timeline.json"
        ],
        evaluator_payload=evaluator_payload,
        reconstructor_payload=reconstructor_payload,
        report_payload=report_payload,
    )
    payloads = {
        "authority-bindings.json": bindings_payload,
        "authority-evaluation-provenance.json": provenance_payload,
        "authority-observations.jsonl": observations_payload,
        "task-authority-contract.json": contract_payload,
        "task-authority-report.json": report_payload,
        **source_assembly_payloads,
        **source_workflow_payloads,
    }
    try:
        partial.mkdir(mode=0o700)
        workflow_output = partial / "workflow-state"
        workflow_output.mkdir(mode=0o700)
        assembly_output = partial / _ASSEMBLY_DIRECTORY
        assembly_output.mkdir(mode=0o700)
        for name in _ROOT_PAYLOAD_NAMES:
            _write_once(partial / name, payloads[name])
        for name in sorted(source_assembly_payloads):
            relative = Path(name).relative_to(_ASSEMBLY_DIRECTORY)
            _write_once(assembly_output / relative, payloads[name])
        for name in _WORKFLOW_PAYLOAD_NAMES:
            _write_once(
                workflow_output / name, payloads[f"workflow-state/{name}"]
            )
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        verify_workflow_state_package(
            directory=workflow_output,
            reconstructor_path=Path(reconstructor_path),
        )
        nested_assembly = verify_authority_observation_assembly(
            directory=assembly_output,
            projector_path=Path(projector_path),
            assembler_path=Path(assembler_path),
        )
        if (
            nested_assembly.manifest_sha256
            != expected_observation_assembly_manifest_sha256
            or encode_authority_observations(nested_assembly.observations)
            != observations_payload
        ):
            raise TaskAuthorityPackageError(
                "nested authority-observation assembly identity disagrees"
            )
        verified = verify_task_authority_package(
            directory=partial,
            projector_path=Path(projector_path),
            assembler_path=Path(assembler_path),
            evaluator_path=Path(evaluator_path),
            reconstructor_path=Path(reconstructor_path),
        )
        if verified.report != report:
            raise TaskAuthorityPackageError(
                "pre-publication authority replay disagrees"
            )
        for directory in (workflow_output, partial):
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return TaskAuthorityPackage(output, report)


def verify_task_authority_package(
    *,
    directory: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
) -> TaskAuthorityPackage:
    """Independently reconstruct workflow state and replay authority evaluation."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise TaskAuthorityPackageError(
            "authority package root must be an absolute real directory"
        )
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise TaskAuthorityPackageError("authority package cannot be listed") from exc
    if names != set(_ROOT_PAYLOAD_NAMES) | {
        "SHA256SUMS",
        "workflow-state",
        _ASSEMBLY_DIRECTORY,
    }:
        raise TaskAuthorityPackageError("authority package file set is invalid")
    workflow_root = root / "workflow-state"
    try:
        workflow = verify_workflow_state_package(
            directory=workflow_root,
            reconstructor_path=Path(reconstructor_path),
        )
    except (OSError, TypeError, ValueError, WorkflowStatePackageError) as exc:
        raise TaskAuthorityPackageError("packaged workflow state is invalid") from exc
    assembly_root = root / _ASSEMBLY_DIRECTORY
    try:
        assembly = verify_authority_observation_assembly(
            directory=assembly_root,
            projector_path=Path(projector_path),
            assembler_path=Path(assembler_path),
        )
    except (
        OSError,
        TypeError,
        ValueError,
        AuthorityObservationAssemblyPackageError,
    ) as exc:
        raise TaskAuthorityPackageError(
            "packaged authority-observation assembly is invalid"
        ) from exc
    payloads = {
        name: _regular_bytes(root / name, name) for name in _ROOT_PAYLOAD_NAMES
    }
    payloads.update(_nested_payloads(assembly_root, _ASSEMBLY_DIRECTORY))
    payloads.update(_workflow_payloads(workflow_root))
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise TaskAuthorityPackageError("authority package checksum manifest disagrees")
    contract, bindings, observations = _decode_inputs(
        payloads["task-authority-contract.json"],
        payloads["authority-bindings.json"],
        payloads["authority-observations.jsonl"],
    )
    nested_observations_payload = payloads[
        f"{_ASSEMBLY_DIRECTORY}/authority-observations.jsonl"
    ]
    if (
        payloads["authority-observations.jsonl"] != nested_observations_payload
        or encode_authority_observations(assembly.observations)
        != nested_observations_payload
    ):
        raise TaskAuthorityPackageError(
            "authority observations disagree with the nested assembly"
        )
    expected = _evaluate(contract, bindings, observations, workflow.timeline)
    expected_report_payload = encode_task_authority_report(expected)
    try:
        observed = decode_task_authority_report(
            payloads["task-authority-report.json"]
        )
    except (TypeError, ValueError) as exc:
        raise TaskAuthorityPackageError("packaged authority report is invalid") from exc
    evaluator_payload = _regular_bytes(Path(evaluator_path), "authority evaluator")
    reconstructor_payload = _regular_bytes(
        Path(reconstructor_path), "workflow-state reconstructor"
    )
    _bound_implementation(
        evaluator_payload,
        "src.ambit.task_authority_evaluator",
        "authority evaluator",
    )
    _bound_implementation(
        reconstructor_payload,
        "src.ambit.workflow_state_reconstruction",
        "workflow-state reconstructor",
    )
    provenance = _provenance_values(
        payloads["authority-evaluation-provenance.json"]
    )
    expected_provenance = _provenance(
        contract=contract,
        bindings=bindings,
        observations=observations,
        contract_payload=payloads["task-authority-contract.json"],
        bindings_payload=payloads["authority-bindings.json"],
        observations_payload=payloads["authority-observations.jsonl"],
        observation_source_manifest_sha256=_sha256(
            payloads[f"{_ASSEMBLY_DIRECTORY}/SHA256SUMS"]
        ),
        workflow_manifest_payload=payloads["workflow-state/SHA256SUMS"],
        workflow_timeline_payload=payloads[
            "workflow-state/workflow-state-timeline.json"
        ],
        evaluator_payload=evaluator_payload,
        reconstructor_payload=reconstructor_payload,
        report_payload=expected_report_payload,
    )
    if (
        observed != expected
        or payloads["task-authority-report.json"] != expected_report_payload
        or payloads["authority-evaluation-provenance.json"] != expected_provenance
    ):
        raise TaskAuthorityPackageError(
            "authority package disagrees with exact sources and implementations"
        )
    return TaskAuthorityPackage(root, observed)
